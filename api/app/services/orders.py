"""Cœur transactionnel du projet A (module 3 et 4).

Lire avec docs/challenges.md :
- A-D1 (survente) : `checkout()` verrouille les lignes de stock (FOR UPDATE) dans
  une seule transaction ; la contrainte CHECK (reserved <= on_hand) est le filet
  de sécurité ultime au niveau de la base.
- A-D2 (falsification de prix) : `checkout()` ne lit que produit + quantité.
- A-D3 (webhooks doublés/falsifiés) : `handle_stripe_event()` insère d'abord
  l'identifiant d'événement dans payment_events (UNIQUE) dans la même transaction.
"""

import logging
import uuid
from datetime import timedelta

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError, bad_request, conflict, forbidden, not_found
from app.core.security import sha256, utcnow
from app.models import (
    Cart,
    Order,
    OrderItem,
    OrderStatusHistory,
    PaymentEvent,
    Product,
    PromoCode,
    Promotion,
    Store,
    User,
)
from app.services import inventory as inv_svc
from app.services import payments, pickup
from app.services.audit import audit
from app.services.email import send_email
from app.services.order_states import transition
from app.services.pricing import compute_totals, format_money

log = logging.getLogger("ql.orders")

ACTIVE_STATUSES = ("pending_payment", "paid", "preparing", "ready_for_pickup")


def _next_number(db: Session) -> str:
    n = db.execute(text("SELECT nextval('order_number_seq')")).scalar_one()
    return f"QL-{utcnow():%y}-{n:06d}"


def checkout(db: Session, user: User, promo_code_text: str | None = None) -> tuple[Order, str]:
    s = get_settings()
    if user.email_verified_at is None:
        raise forbidden("email_not_verified", "Vérifiez votre courriel avant de commander")
    cart = db.scalar(select(Cart).where(Cart.user_id == user.id).with_for_update())
    if cart is None or not cart.items:
        raise bad_request("cart_empty", "Le panier est vide")
    if cart.store_id is None:
        raise bad_request("store_required", "Choisissez un magasin de cueillette")
    store = db.get(Store, cart.store_id)

    quantities = {i.product_id: i.quantity for i in cart.items}
    for pid, qty in quantities.items():
        if not 1 <= qty <= s.max_qty_per_product:
            raise bad_request("quantity_limit", "Quantité maximale : 20 par produit", {"product_id": pid})
    products = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(quantities.keys())))}
    inactive = [pid for pid in quantities if pid not in products or not products[pid].is_active]
    if inactive:
        raise conflict("product_unavailable", "Produit retiré du catalogue", {"product_ids": inactive})

    promo = None
    if promo_code_text:
        # Verrou sur le code : deux clients ne peuvent pas prendre la 100e utilisation (A-ORD-10).
        promo = db.scalar(select(PromoCode).where(PromoCode.code == promo_code_text.strip()).with_for_update())
        if promo is None:
            raise bad_request("promo_invalid", "Code promotionnel invalide")
        if promo.used_count >= promo.max_uses:
            raise conflict("promo_exhausted", "Ce code a atteint sa limite d'utilisation")
        p = db.get(Promotion, promo.promotion_id)
        now = utcnow()
        if not p or not p.is_active or not (p.starts_at <= now <= p.ends_at):
            raise bad_request("promo_invalid", "Code promotionnel expiré")

    totals = compute_totals(db, [(products[pid], qty) for pid, qty in sorted(quantities.items())], promo)

    order = Order(
        id=uuid.uuid4(),
        number=_next_number(db),
        user_id=user.id,
        store_id=store.id,
        status="pending_payment",
        subtotal_cents=totals.subtotal_cents,
        discount_cents=totals.discount_cents,
        gst_cents=totals.gst_cents,
        qst_cents=totals.qst_cents,
        total_cents=totals.total_cents,
        gst_rate_per_100000=totals.gst_rate,
        qst_rate_per_100000=totals.qst_rate,
        promo_code_id=promo.id if promo else None,
        reservation_expires_at=utcnow() + timedelta(minutes=s.reservation_minutes),
        customer_last_name=user.last_name,
    )
    db.add(order)
    db.flush()
    db.add(OrderStatusHistory(order_id=order.id, from_status=None, to_status="pending_payment", actor_id=user.id))

    # --- Réservation atomique (A-ORD-04 / A-D1) ---
    rows = inv_svc.lock_rows(db, store.id, list(quantities))
    missing = []
    for pid, qty in sorted(quantities.items()):
        inv = rows.get(pid)
        if inv is None or inv.available < qty:
            missing.append({"product_id": pid, "requested": qty, "available": inv.available if inv else 0})
    if missing:
        db.rollback()
        raise conflict("insufficient_stock", "Stock insuffisant dans ce magasin", {"items": missing})
    for line in totals.lines:
        inv_svc.reserve(db, rows[line.product.id], line.quantity, order.id, user.id)
        db.add(
            OrderItem(
                order_id=order.id,
                product_id=line.product.id,
                quantity=line.quantity,
                unit_price_cents=line.unit_price_cents,
                product_name_snapshot=line.product.name_fr if user.language == "fr" else line.product.name_en,
                sku_snapshot=line.product.sku,
            )
        )
    if promo:
        promo.used_count += 1
    db.commit()  # la réservation est acquise ; le paiement se fait hors transaction

    try:
        session = payments.create_checkout_session(
            order.id, order.number, [{"amount": order.total_cents}], user.email, user.language
        )
    except payments.PaymentError:
        expire_order(db, order.id, reason="Erreur du fournisseur de paiement")
        raise ApiError(502, "payment_provider_error", "Le paiement est temporairement indisponible") from None
    order = db.get(Order, order.id)
    order.stripe_checkout_session_id = session.id
    db.commit()
    return order, session.url


def _release_all(db: Session, order: Order, reason: str) -> None:
    # Ordre des verrous identique à checkout() (code promo PUIS stock) : pas d'interblocage.
    if order.promo_code_id:
        code = db.scalar(select(PromoCode).where(PromoCode.id == order.promo_code_id).with_for_update())
        if code and code.used_count > 0:
            code.used_count -= 1
    rows = inv_svc.lock_rows(db, order.store_id, [i.product_id for i in order.items])
    for item in order.items:
        inv_svc.release(db, rows[item.product_id], item.quantity, order.id, reason)


def expire_order(db: Session, order_id: uuid.UUID, reason: str = "Réservation expirée") -> bool:
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None or order.status != "pending_payment":
        db.rollback()
        return False
    _release_all(db, order, reason)
    transition(db, order, "expired", None, reason)
    db.commit()
    return True


def expire_stale_reservations(db: Session) -> int:
    """Tâche planifiée : libère les réservations de plus de 15 min (RA-A-02)."""
    ids = db.scalars(
        select(Order.id).where(Order.status == "pending_payment", Order.reservation_expires_at < utcnow())
    ).all()
    return sum(1 for oid in ids if expire_order(db, oid))


# ---------- Webhook Stripe ----------
def handle_stripe_event(db: Session, event: dict) -> str:
    """Traitement idempotent. Renvoie 'processed', 'duplicate' ou 'ignored'."""
    inserted = db.execute(
        pg_insert(PaymentEvent)
        .values(stripe_event_id=event["id"], type=event["type"], payload=event)
        .on_conflict_do_nothing(index_elements=["stripe_event_id"])
        .returning(PaymentEvent.id)
    ).scalar()
    if inserted is None:
        db.rollback()
        return "duplicate"

    obj = event.get("data", {}).get("object", {})
    meta = obj.get("metadata") or {}
    order_id = meta.get("order_id") or obj.get("client_reference_id")
    if event["type"] not in ("checkout.session.completed", "payment_intent.succeeded", "checkout.session.expired"):
        db.commit()
        return "ignored"
    if not order_id:
        db.commit()
        return "ignored"
    order = db.scalar(select(Order).where(Order.id == uuid.UUID(order_id)).with_for_update())
    if order is None:
        db.commit()
        return "ignored"

    if event["type"] == "checkout.session.expired":
        db.commit()
        expire_order(db, order.id, "Session de paiement expirée")
        return "processed"

    amount = obj.get("amount_total") or obj.get("amount_received") or obj.get("amount")
    if amount is not None and int(amount) != order.total_cents:
        log.error("payment amount mismatch", extra={"event": "payment.mismatch"})
        audit(db, None, "payment.amount_mismatch", "order", order.id, after={"amount": amount})
        db.commit()
        return "ignored"

    pi = obj.get("payment_intent") if obj.get("object") == "checkout.session" else obj.get("id")
    if order.status == "pending_payment":
        rows = inv_svc.lock_rows(db, order.store_id, [i.product_id for i in order.items])
        for item in order.items:
            inv_svc.commit_sale(db, rows[item.product_id], item.quantity, order.id)
        order.stripe_payment_intent_id = pi or order.stripe_payment_intent_id
        order.reservation_expires_at = None
        transition(db, order, "paid", None, "Paiement confirmé par webhook")
        db.commit()
        _send_confirmation(db, order)
        return "processed"

    if order.status == "expired":
        # Paiement tardif : on tente de reprendre le stock ; sinon remboursement automatique.
        rows = inv_svc.lock_rows(db, order.store_id, [i.product_id for i in order.items])
        if all(rows.get(i.product_id) and rows[i.product_id].available >= i.quantity for i in order.items):
            for item in order.items:
                inv_svc.reserve(db, rows[item.product_id], item.quantity, order.id, None)
                inv_svc.commit_sale(db, rows[item.product_id], item.quantity, order.id)
            order.stripe_payment_intent_id = pi
            transition(db, order, "paid", None, "Paiement tardif accepté")
            db.commit()
            _send_confirmation(db, order)
        else:
            order.stripe_payment_intent_id = pi
            payments.refund(pi, order.total_cents)
            transition(db, order, "paid", None, "Paiement tardif")
            transition(db, order, "cancelled", None, "Stock épuisé après expiration")
            transition(db, order, "refunded", None, "Remboursement automatique")
            # les quantités n'ont jamais été vendues : on enregistre seulement l'état
            db.commit()
        return "processed"

    # Déjà payée (événement payment_intent.succeeded après checkout.session.completed, etc.)
    db.commit()
    return "ignored"


def _send_confirmation(db: Session, order: Order) -> None:
    user = db.get(User, order.user_id)
    store = db.get(Store, order.store_id)
    lang = user.language if user else "fr"
    summary = "\n".join(f"- {i.quantity} × {i.product_name_snapshot}" for i in order.items)
    if user:
        send_email(
            user.email,
            "order_confirmed",
            lang,
            number=order.number,
            summary=summary,
            total=format_money(order.total_cents, lang),
            store=store.name,
        )


# ---------- Lecture côté client (propriétaire seulement : A-D4) ----------
def get_owned_order(db: Session, user_id: uuid.UUID, order_id: uuid.UUID) -> Order:
    order = db.get(Order, order_id)
    if order is None or order.user_id != user_id:
        raise not_found("order_not_found")  # 404 même si elle existe : on ne révèle rien
    return order


def _refund_and_restock(db: Session, order: Order, actor_id: uuid.UUID | None, reason: str) -> None:
    rows = inv_svc.lock_rows(db, order.store_id, [i.product_id for i in order.items])
    for item in order.items:
        inv_svc.restock_return(db, rows[item.product_id], item.quantity, order.id, actor_id, reason)
    payments.refund(order.stripe_payment_intent_id, order.total_cents)
    order.pickup_token_hash = None
    transition(db, order, "cancelled", actor_id, reason)
    transition(db, order, "refunded", actor_id, "Remboursement Stripe (test)")


def cancel_by_client(db: Session, user: User, order_id: uuid.UUID) -> Order:
    order = db.scalar(select(Order).where(Order.id == order_id).with_for_update())
    if order is None or order.user_id != user.id:
        raise not_found("order_not_found")
    if order.status == "pending_payment":
        db.commit()
        expire_order(db, order.id, "Annulée par le client avant paiement")
        return db.get(Order, order_id)
    if order.status != "paid":  # RA-A-05
        raise conflict("cancel_not_allowed", "La commande est déjà en préparation ; contactez le magasin")
    _refund_and_restock(db, order, user.id, "Annulation par le client")
    audit(db, user.id, "order.cancel", "order", order.id)
    db.commit()
    send_email(user.email, "order_refunded", user.language, number=order.number)
    return order


def cancel_by_manager(db: Session, actor: User, order: Order, reason: str, ip: str | None) -> Order:
    if order.status in ("paid", "preparing", "ready_for_pickup"):
        _refund_and_restock(db, order, actor.id, reason)
    elif order.status == "pending_payment":
        _release_all(db, order, reason)
        transition(db, order, "cancelled", actor.id, reason)
    else:
        raise conflict("cancel_not_allowed", "Cette commande ne peut plus être annulée")
    audit(db, actor.id, "order.cancel_manager", "order", order.id, after={"reason": reason}, ip=ip)
    db.commit()
    owner = db.get(User, order.user_id)
    if owner and order.status == "refunded":
        send_email(owner.email, "order_refunded", owner.language, number=order.number)
    return order


# ---------- Personnel : préparation et cueillette ----------
def staff_get_order(db: Session, order_id: uuid.UUID, store_ids: list[int] | None, lock: bool = False) -> Order:
    q = select(Order).where(Order.id == order_id)
    if lock:
        q = q.with_for_update()
    order = db.scalar(q)
    if order is None or (store_ids is not None and order.store_id not in store_ids):
        raise not_found("order_not_found")
    return order


def set_item_prepared(db: Session, order: Order, item_id: int, prepared: bool, actor_id: uuid.UUID) -> Order:
    if order.status == "paid":
        transition(db, order, "preparing", actor_id, "Préparation commencée")
    if order.status != "preparing":
        raise conflict("invalid_transition", "La commande n'est pas en préparation")
    item = next((i for i in order.items if i.id == item_id), None)
    if item is None:
        raise not_found("item_not_found")
    item.prepared = prepared
    db.commit()
    return order


def mark_ready(db: Session, order: Order, actor_id: uuid.UUID) -> Order:
    if order.status == "paid":
        transition(db, order, "preparing", actor_id, "Préparation")
    if any(not i.prepared for i in order.items):
        for i in order.items:  # « tout préparé » implicite si le commis clique Prête
            i.prepared = True
    transition(db, order, "ready_for_pickup", actor_id)
    order.ready_at = utcnow()
    pickup.issue(order)
    db.commit()
    owner = db.get(User, order.user_id)
    store = db.get(Store, order.store_id)
    if owner:
        send_email(owner.email, "order_ready", owner.language, number=order.number, store=store.name)
    return order


def validate_pickup(
    db: Session,
    actor: User,
    store_id: int,
    token: str | None,
    order_number: str | None,
    last_name: str | None,
    ip: str | None,
) -> Order:
    """A-PCK-02/03. Messages clairs pour le commis ; aucun changement si refus."""
    if token:
        try:
            data = pickup.parse(token)
        except pickup.PickupTokenError as exc:
            raise ApiError(400, exc.code, "Code QR invalide") from exc
        order = db.scalar(select(Order).where(Order.id == uuid.UUID(data["o"])).with_for_update())
        if order is None:
            raise ApiError(400, "pickup_token_forged", "Code QR invalide")
        if data["s"] != order.store_id:
            raise ApiError(400, "pickup_token_forged", "Code QR invalide")
    elif order_number and last_name:
        order = db.scalar(select(Order).where(Order.number == order_number.strip().upper()).with_for_update())
        if order is None or (order.customer_last_name or "").strip().lower() != last_name.strip().lower():
            raise ApiError(404, "pickup_not_found", "Aucune commande ne correspond")
    else:
        raise bad_request("pickup_input_required", "Code QR ou numéro + nom requis")

    if order.store_id != store_id:
        store = db.get(Store, order.store_id)
        raise ApiError(409, "pickup_wrong_store", "Commande appartenant à un autre magasin", {"store": store.name})
    if order.status == "picked_up":
        clerk = db.get(User, order.picked_up_by) if order.picked_up_by else None
        raise ApiError(
            409,
            "pickup_already_done",
            "Déjà récupérée",
            {
                "picked_up_at": order.picked_up_at.isoformat() if order.picked_up_at else None,
                "by": f"{clerk.first_name} {clerk.last_name}" if clerk else None,
            },
        )
    if order.status != "ready_for_pickup":
        raise ApiError(409, "pickup_not_ready", "La commande n'est pas prête", {"status": order.status})
    if token and (order.pickup_token_hash is None or order.pickup_token_hash != sha256(token.strip())):
        raise ApiError(400, "pickup_token_revoked", "Ce code n'est plus valide")

    transition(db, order, "picked_up", actor.id, "Cueillette validée")
    order.picked_up_by = actor.id
    order.picked_up_at = utcnow()
    order.pickup_token_hash = None  # usage unique
    audit(db, actor.id, "order.picked_up", "order", order.id, ip=ip)
    db.commit()
    return order


def overdue_pickups(db: Session, store_id: int) -> list[Order]:
    """A-PCK-04 : commandes prêtes depuis plus de 7 jours."""
    limit = utcnow() - timedelta(days=get_settings().unpicked_days)
    return list(
        db.scalars(
            select(Order)
            .where(Order.store_id == store_id, Order.status == "ready_for_pickup", Order.ready_at < limit)
            .order_by(Order.ready_at)
        )
    )


def process_return(db: Session, actor: User, order: Order, lines: list[tuple[int, int, bool]], ip: str | None) -> Order:
    """A-INV-06 (Could) : retour complet dans les 30 jours. lines = (item_id, qty, revendable)."""
    if order.status != "picked_up" or order.picked_up_at is None:
        raise conflict("return_not_allowed", "Seules les commandes récupérées peuvent être retournées")
    if order.picked_up_at < utcnow() - timedelta(days=get_settings().return_days):
        raise conflict("return_window_passed", "Délai de 30 jours dépassé")
    rows = inv_svc.lock_rows(db, order.store_id, [i.product_id for i in order.items])
    items = {i.id: i for i in order.items}
    for item_id, qty, resellable in lines:
        item = items.get(item_id)
        if item is None or not 1 <= qty <= item.quantity:
            raise bad_request("invalid_return_line", "Ligne de retour invalide", {"item_id": item_id})
        if resellable:
            inv_svc.restock_return(db, rows[item.product_id], qty, order.id, actor.id, "Retour client")
    payments.refund(order.stripe_payment_intent_id, order.total_cents)
    transition(db, order, "refunded", actor.id, "Retour en magasin")
    audit(db, actor.id, "order.return", "order", order.id, ip=ip)
    db.commit()
    return order


def count_by_status(db: Session, store_id: int | None = None) -> dict[str, int]:
    q = select(Order.status, func.count()).group_by(Order.status)
    if store_id:
        q = q.where(Order.store_id == store_id)
    return {s: c for s, c in db.execute(q)}
