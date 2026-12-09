"""Panier, paiement, commandes du client, webhook Stripe (modules 3 et 4)."""

import uuid

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import CurrentUser, client_only
from app.core.errors import ApiError, bad_request, conflict, not_found
from app.db import get_db
from app.models import Cart, CartItem, Order, Product, Store
from app.schemas.common import Page
from app.schemas.orders import (
    CartItemIn,
    CartLineOut,
    CartMergeIn,
    CartOut,
    CartQtyIn,
    CartStoreIn,
    CheckoutIn,
    CheckoutOut,
    OrderOut,
    OrderSummaryOut,
    PickupQrOut,
)
from app.services import catalog, payments, pickup
from app.services import orders as order_svc
from app.services.inventory import availability_label
from app.services.pricing import compute_totals

router = APIRouter(tags=["cart & orders"])


def _get_cart(db: Session, user_id: uuid.UUID) -> Cart:
    cart = db.scalar(select(Cart).where(Cart.user_id == user_id))
    if cart is None:
        cart = Cart(user_id=user_id)
        db.add(cart)
        db.flush()
    return cart


def _cart_out(db: Session, cart: Cart) -> CartOut:
    ids = [i.product_id for i in cart.items]
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(ids)))} if ids else {}
    inv = catalog.availability_map(db, ids, cart.store_id) if cart.store_id else {}
    items = [(products[i.product_id], i.quantity) for i in cart.items if i.product_id in products]
    totals = compute_totals(db, items)
    lines, unavailable = [], []
    for line in totals.lines:
        p = line.product
        status = availability_label(inv.get(p.id)) if cart.store_id else None
        ok = None
        if cart.store_id:
            row = inv.get(p.id)
            ok = bool(row and row.available >= line.quantity and p.is_active)
            if not ok:
                unavailable.append(p.id)
        lines.append(
            CartLineOut(
                product_id=p.id,
                sku=p.sku,
                name_fr=p.name_fr,
                name_en=p.name_en,
                image_url=p.images[0].url if p.images else None,
                quantity=line.quantity,
                unit_price_cents=line.unit_price_cents,
                discount_cents=line.discount_cents,
                line_total_cents=line.line_total_cents,
                available_in_store=ok,
                availability_status=status,
            )
        )
    return CartOut(
        store_id=cart.store_id,
        items=lines,
        subtotal_cents=totals.subtotal_cents,
        discount_cents=totals.discount_cents,
        gst_cents=totals.gst_cents,
        qst_cents=totals.qst_cents,
        total_cents=totals.total_cents,
        applied_promotions=totals.applied_promotions,
        unavailable_product_ids=unavailable,
    )


def _check_product(db: Session, product_id: int) -> Product:
    p = db.get(Product, product_id)
    if p is None or not p.is_active:
        raise not_found("product_not_found")
    return p


@router.get("/cart", response_model=CartOut)
def get_cart(cu: CurrentUser = Depends(client_only), db: Session = Depends(get_db)) -> CartOut:
    cart = _get_cart(db, cu.id)
    db.commit()
    return _cart_out(db, cart)


@router.put("/cart", response_model=CartOut)
def set_store(body: CartStoreIn, cu: CurrentUser = Depends(client_only), db: Session = Depends(get_db)) -> CartOut:
    if db.get(Store, body.store_id) is None:
        raise bad_request("store_invalid", "Magasin inconnu")
    cart = _get_cart(db, cu.id)
    cart.store_id = body.store_id
    db.commit()
    return _cart_out(db, cart)


@router.post("/cart/items", response_model=CartOut)
def add_item(body: CartItemIn, cu: CurrentUser = Depends(client_only), db: Session = Depends(get_db)) -> CartOut:
    _check_product(db, body.product_id)
    cart = _get_cart(db, cu.id)
    item = next((i for i in cart.items if i.product_id == body.product_id), None)
    max_q = get_settings().max_qty_per_product
    if item:
        if item.quantity + body.quantity > max_q:
            raise bad_request("quantity_limit", f"Maximum {max_q} par produit")
        item.quantity += body.quantity
    else:
        cart.items.append(CartItem(product_id=body.product_id, quantity=body.quantity))
    db.commit()
    return _cart_out(db, cart)


@router.patch("/cart/items/{product_id}", response_model=CartOut)
def set_qty(
    product_id: int, body: CartQtyIn, cu: CurrentUser = Depends(client_only), db: Session = Depends(get_db)
) -> CartOut:
    cart = _get_cart(db, cu.id)
    item = next((i for i in cart.items if i.product_id == product_id), None)
    if item is None:
        raise not_found("cart_item_not_found")
    item.quantity = body.quantity
    db.commit()
    return _cart_out(db, cart)


@router.delete("/cart/items/{product_id}", response_model=CartOut)
def remove_item(product_id: int, cu: CurrentUser = Depends(client_only), db: Session = Depends(get_db)) -> CartOut:
    cart = _get_cart(db, cu.id)
    cart.items = [i for i in cart.items if i.product_id != product_id]
    db.commit()
    return _cart_out(db, cart)


@router.post("/cart/merge", response_model=CartOut)
def merge(body: CartMergeIn, cu: CurrentUser = Depends(client_only), db: Session = Depends(get_db)) -> CartOut:
    """Fusion du panier invité (stockage local) à la connexion (A-ORD-01)."""
    cart = _get_cart(db, cu.id)
    max_q = get_settings().max_qty_per_product
    existing = {i.product_id: i for i in cart.items}
    for line in body.items:
        p = db.get(Product, line.product_id)
        if p is None or not p.is_active:
            continue
        if line.product_id in existing:
            existing[line.product_id].quantity = min(max_q, existing[line.product_id].quantity + line.quantity)
        else:
            item = CartItem(product_id=line.product_id, quantity=min(max_q, line.quantity))
            cart.items.append(item)
            existing[line.product_id] = item
    db.commit()
    return _cart_out(db, cart)


@router.post("/checkout", response_model=CheckoutOut, status_code=201)
def checkout(body: CheckoutIn, cu: CurrentUser = Depends(client_only), db: Session = Depends(get_db)) -> CheckoutOut:
    order, url = order_svc.checkout(db, cu.user, body.promo_code)
    return CheckoutOut(
        order_id=order.id,
        number=order.number,
        total_cents=order.total_cents,
        checkout_url=url,
        reservation_expires_at=order.reservation_expires_at,
    )


@router.post("/webhooks/stripe", include_in_schema=True, tags=["webhooks"])
async def stripe_webhook(request: Request) -> dict:
    """Appelé par Stripe seulement. Signature vérifiée sur le corps BRUT (A-ORD-05)."""
    payload = await request.body()
    try:
        event = payments.verify_webhook(payload, request.headers.get("stripe-signature"))
    except ValueError as exc:
        raise ApiError(400, "invalid_signature", "Signature invalide") from exc
    from app.db import SessionLocal

    db = SessionLocal()
    try:
        result = order_svc.handle_stripe_event(db, event)
    finally:
        db.close()
    return {"received": True, "result": result}


@router.post("/checkout/simulate/{order_id}", tags=["dev"], include_in_schema=False)
def simulate_payment(
    order_id: uuid.UUID, cu: CurrentUser = Depends(client_only), db: Session = Depends(get_db)
) -> dict:
    """Mode démo SANS clé Stripe : produit un événement signé identique à celui de Stripe.
    Désactivé dès qu'une clé Stripe est configurée et en production."""
    s = get_settings()
    if s.stripe_secret_key or s.is_production:
        raise not_found()
    order = order_svc.get_owned_order(db, cu.id, order_id)
    if order.status != "pending_payment":
        raise conflict("invalid_transition", "Commande déjà traitée")
    event = payments.simulated_event(order.stripe_checkout_session_id or "cs_sim", order.id, order.total_cents)
    import json

    result = order_svc.handle_stripe_event(db, json.loads(event))
    return {"result": result}


@router.get("/orders", response_model=Page[OrderSummaryOut])
def my_orders(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=50),
    cu: CurrentUser = Depends(client_only),
    db: Session = Depends(get_db),
) -> Page[OrderSummaryOut]:
    base = select(Order).where(Order.user_id == cu.id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    items = db.scalars(base.order_by(Order.created_at.desc()).offset((page - 1) * size).limit(size)).all()
    return Page(items=items, total=total, page=page, size=size)


@router.get("/orders/{order_id}", response_model=OrderOut)
def my_order(order_id: uuid.UUID, cu: CurrentUser = Depends(client_only), db: Session = Depends(get_db)) -> Order:
    return order_svc.get_owned_order(db, cu.id, order_id)


@router.post("/orders/{order_id}/cancel", response_model=OrderOut)
def cancel(order_id: uuid.UUID, cu: CurrentUser = Depends(client_only), db: Session = Depends(get_db)) -> Order:
    return order_svc.cancel_by_client(db, cu.user, order_id)


@router.get("/orders/{order_id}/pickup-qr", response_model=PickupQrOut)
def pickup_qr(
    order_id: uuid.UUID, cu: CurrentUser = Depends(client_only), db: Session = Depends(get_db)
) -> PickupQrOut:
    order = order_svc.get_owned_order(db, cu.id, order_id)
    if order.status != "ready_for_pickup" or not order.pickup_nonce:
        raise conflict("pickup_not_ready", "La commande n'est pas encore prête")
    return PickupQrOut(
        token=pickup.build(order),
        expires_at=order.pickup_expires_at,
        order_number=order.number,
        store_id=order.store_id,
    )
