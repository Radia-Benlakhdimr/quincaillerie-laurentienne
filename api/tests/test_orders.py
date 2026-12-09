"""Module 3 — panier, prix, paiement, webhooks, machine à états (A-ORD-*, A-D1, A-D2, A-D3, A-D6)."""

import uuid
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from decimal import Decimal

import pytest
from sqlalchemy import func, select

from app.core.security import utcnow
from app.db import SessionLocal
from app.models import Cart, CartItem, Inventory, Order, PaymentEvent, PromoCode, Promotion, User
from app.services import inventory as inv_svc
from app.services import orders as order_svc
from app.services.order_states import ALLOWED, can_transition, transition
from app.services.pricing import tax_cents
from tests.conftest import make_user
from tests.helpers import buy, checkout, fill_cart, webhook

API = "/api/v1"


def test_server_side_pricing_ignores_client_price(client, mk, world):
    """A-D2 : un prix falsifié envoyé par le client est ignoré."""
    _, h = mk()
    p = world["products"][0]  # 199,99 $
    client.put(f"{API}/cart", json={"store_id": world["s1"].id}, headers=h)
    client.post(
        f"{API}/cart/items", json={"product_id": p.id, "quantity": 2, "price_cents": 1, "unit_price": 0.01}, headers=h
    )
    r = client.post(f"{API}/checkout", json={"total_cents": 1, "subtotal_cents": 1}, headers=h)
    assert r.status_code == 201
    assert r.json()["total_cents"] == 39998 + 2000 + 3990  # sous-total + TPS + TVQ calculés par le serveur


def test_taxes_rounding_with_integer_cents():
    """A-D6 : 0,1 + 0,2 ≠ 0,3 en float ; nous calculons en cents entiers avec arrondi documenté."""
    assert 0.1 + 0.2 != 0.3
    assert 10 + 20 == 30  # en cents
    assert tax_cents(1999, 5000) == 100  # 99,95 ¢ → 100 ¢
    assert tax_cents(1999, 9975) == 199  # 199,40 ¢ → 199 ¢
    assert tax_cents(10, 5000) == 1  # 0,5 ¢ → 1 ¢ (demi vers le haut)
    total = Decimal("0")
    for _ in range(1000):
        total += Decimal("0.10")
    assert total == Decimal("100.00")


def test_cart_shared_across_devices_and_merge(client, mk, world):
    u, h = mk()
    p1, p2 = world["products"][0], world["products"][1]
    client.post(f"{API}/cart/items", json={"product_id": p1.id, "quantity": 1}, headers=h)
    # « autre appareil » = même compte, même panier serveur
    r = client.post(
        f"{API}/cart/merge",
        json={"items": [{"product_id": p1.id, "quantity": 2}, {"product_id": p2.id, "quantity": 30}]},
        headers=h,
    )
    qty = {i["product_id"]: i["quantity"] for i in r.json()["items"]}
    assert qty == {p1.id: 3, p2.id: 20}  # plafonné à 20 (RA-A-07)


def test_quantity_limit_20(client, mk, world):
    _, h = mk()
    p = world["products"][0]
    assert client.post(f"{API}/cart/items", json={"product_id": p.id, "quantity": 21}, headers=h).status_code == 422
    client.post(f"{API}/cart/items", json={"product_id": p.id, "quantity": 15}, headers=h)
    assert (
        client.post(f"{API}/cart/items", json={"product_id": p.id, "quantity": 6}, headers=h).json()["code"]
        == "quantity_limit"
    )


def test_cart_flags_unavailable_items_in_store(client, db, mk, world):
    _, h = mk()
    p = world["products"][0]
    inv = db.get(Inventory, (p.id, world["s2"].id))
    inv.on_hand = 1
    db.commit()
    fill_cart(client, h, world["s2"].id, [(p.id, 3)])
    cart = client.get(f"{API}/cart", headers=h).json()
    assert cart["unavailable_product_ids"] == [p.id]
    assert checkout(client, h).json()["code"] == "insufficient_stock"


def test_checkout_reserves_then_webhook_sells(client, db, mk, world):
    _, h = mk()
    p = world["products"][0]
    fill_cart(client, h, world["s1"].id, [(p.id, 2)])
    data = checkout(client, h).json()
    inv = db.get(Inventory, (p.id, world["s1"].id))
    assert (inv.on_hand, inv.reserved) == (50, 2)
    assert webhook(client, data["order_id"], data["total_cents"]).json()["result"] == "processed"
    db.expire_all()
    inv = db.get(Inventory, (p.id, world["s1"].id))
    assert (inv.on_hand, inv.reserved) == (48, 0)
    assert db.get(Order, uuid.UUID(data["order_id"])).status == "paid"
    assert not inv_svc.ledger_mismatches(db) and not inv_svc.reserved_mismatches(db)


def test_forged_webhook_rejected(client, mk, world):
    """A-D3 : événement sans signature valide → 400."""
    _, h = mk()
    fill_cart(client, h, world["s1"].id, [(world["products"][0].id, 1)])
    data = checkout(client, h).json()
    assert webhook(client, data["order_id"], data["total_cents"], signed=False).status_code == 400
    import json

    payload = json.dumps({"id": "evt_x", "type": "checkout.session.completed", "data": {"object": {}}}).encode()
    bad = client.post(f"{API}/webhooks/stripe", content=payload, headers={"Stripe-Signature": "t=1,v1=deadbeef"})
    assert bad.status_code == 400


def test_duplicate_webhook_is_idempotent(client, db, mk, world):
    """A-D3 / A-ORD-06 : rejouer le même événement → une seule vente, une seule déduction."""
    _, h = mk()
    p = world["products"][0]
    fill_cart(client, h, world["s1"].id, [(p.id, 3)])
    data = checkout(client, h).json()
    first = webhook(client, data["order_id"], data["total_cents"], event_id="evt_same")
    second = webhook(client, data["order_id"], data["total_cents"], event_id="evt_same")
    assert first.json()["result"] == "processed" and second.json()["result"] == "duplicate"
    assert db.scalar(select(func.count()).select_from(PaymentEvent)) == 1
    assert db.get(Inventory, (p.id, world["s1"].id)).on_hand == 47


def test_webhook_amount_mismatch_ignored(client, db, mk, world):
    _, h = mk()
    fill_cart(client, h, world["s1"].id, [(world["products"][0].id, 1)])
    data = checkout(client, h).json()
    assert webhook(client, data["order_id"], 1).json()["result"] == "ignored"
    assert db.get(Order, uuid.UUID(data["order_id"])).status == "pending_payment"


def test_reservation_expires_after_15_minutes(client, db, mk, world):
    _, h = mk()
    p = world["products"][0]
    fill_cart(client, h, world["s1"].id, [(p.id, 4)])
    data = checkout(client, h).json()
    o = db.get(Order, uuid.UUID(data["order_id"]))
    o.reservation_expires_at = utcnow() - timedelta(seconds=1)
    db.commit()
    assert order_svc.expire_stale_reservations(SessionLocal()) == 1
    db.expire_all()
    assert db.get(Order, o.id).status == "expired"
    assert db.get(Inventory, (p.id, world["s1"].id)).reserved == 0
    assert not inv_svc.reserved_mismatches(db)


def test_late_payment_after_expiry_still_honoured_if_stock(client, db, mk, world):
    _, h = mk()
    p = world["products"][0]
    fill_cart(client, h, world["s1"].id, [(p.id, 1)])
    data = checkout(client, h).json()
    order_svc.expire_order(SessionLocal(), uuid.UUID(data["order_id"]))
    assert webhook(client, data["order_id"], data["total_cents"]).json()["result"] == "processed"
    db.expire_all()
    assert db.get(Order, uuid.UUID(data["order_id"])).status == "paid"
    assert not inv_svc.ledger_mismatches(db) and not inv_svc.reserved_mismatches(db)


def test_late_payment_refunded_when_stock_gone(client, db, mk, world):
    _, h = mk()
    p = world["products"][0]
    inv = db.get(Inventory, (p.id, world["s2"].id))
    fill_cart(client, h, world["s2"].id, [(p.id, 10)])
    data = checkout(client, h).json()
    order_svc.expire_order(SessionLocal(), uuid.UUID(data["order_id"]))
    db.expire_all()
    inv = db.get(Inventory, (p.id, world["s2"].id))
    inv.on_hand = 0
    db.commit()
    webhook(client, data["order_id"], data["total_cents"])
    db.expire_all()
    assert db.get(Order, uuid.UUID(data["order_id"])).status == "refunded"


@pytest.mark.parametrize("current,target", [(c, t) for c, ts in ALLOWED.items() for t in ts])
def test_valid_transitions(db, world, current, target):
    u = make_user(db)
    o = Order(
        number=f"T-{uuid.uuid4().hex[:6]}",
        user_id=u.id,
        store_id=world["s1"].id,
        status=current,
        subtotal_cents=0,
        discount_cents=0,
        gst_cents=0,
        qst_cents=0,
        total_cents=0,
        gst_rate_per_100000=5000,
        qst_rate_per_100000=9975,
    )
    db.add(o)
    db.flush()
    transition(db, o, target, u.id)
    assert o.status == target and o.history[-1].to_status == target


STATUSES = ["pending_payment", "paid", "preparing", "ready_for_pickup", "picked_up", "cancelled", "refunded", "expired"]


@pytest.mark.parametrize("current", STATUSES)
@pytest.mark.parametrize("target", STATUSES)
def test_invalid_transitions_refused(current, target):
    if target in ALLOWED[current]:
        return
    assert not can_transition(current, target)


def test_invalid_transition_raises(db, world):
    from app.core.errors import ApiError

    u = make_user(db)
    o = Order(
        number="T-1",
        user_id=u.id,
        store_id=world["s1"].id,
        status="picked_up",
        subtotal_cents=0,
        discount_cents=0,
        gst_cents=0,
        qst_cents=0,
        total_cents=0,
        gst_rate_per_100000=5000,
        qst_rate_per_100000=9975,
    )
    db.add(o)
    db.flush()
    with pytest.raises(ApiError) as e:
        transition(db, o, "paid", u.id)
    assert e.value.status_code == 409


def test_client_cancel_before_preparation_refunds_and_restocks(client, db, mk, world):
    _, h = mk()
    p = world["products"][0]
    oid = buy(client, h, world["s1"].id, [(p.id, 2)])
    r = client.post(f"{API}/orders/{oid}/cancel", headers=h)
    assert r.json()["status"] == "refunded"
    db.expire_all()
    assert db.get(Inventory, (p.id, world["s1"].id)).on_hand == 50
    assert not inv_svc.ledger_mismatches(db)


def test_client_cannot_cancel_once_preparing(client, db, mk, world):
    _, h = mk()
    _, staff = mk("clerk", [world["s1"]])
    oid = buy(client, h, world["s1"].id, [(world["products"][0].id, 1)])
    client.post(f"{API}/staff/orders/{oid}/ready", headers=staff)
    assert client.post(f"{API}/orders/{oid}/cancel", headers=h).json()["code"] == "cancel_not_allowed"


def test_price_change_not_retroactive(client, db, mk, world):
    """RA-A-09 : la commande garde le prix d'achat."""
    _, h = mk()
    p = world["products"][1]
    oid = buy(client, h, world["s1"].id, [(p.id, 1)])
    p.price_cents = 99999
    db.commit()
    order = client.get(f"{API}/orders/{oid}", headers=h).json()
    assert order["items"][0]["unit_price_cents"] == 1899


def test_promotion_and_promo_code(client, db, mk, world):
    _, h = mk()
    now = utcnow()
    promo = Promotion(
        name="10 %",
        type="percent",
        value=1000,
        scope="order",
        starts_at=now - timedelta(days=1),
        ends_at=now + timedelta(days=1),
    )
    db.add(promo)
    db.flush()
    db.add(PromoCode(code="BIENVENUE10", promotion_id=promo.id, max_uses=1))
    db.add(
        Promotion(
            name="Perceuses -20 %",
            type="percent",
            value=2000,
            scope="category",
            category_id=world["cat"].id,
            starts_at=now - timedelta(days=1),
            ends_at=now + timedelta(days=1),
        )
    )
    db.commit()
    fill_cart(client, h, world["s1"].id, [(world["products"][2].id, 1)])  # 8,99 $
    cart = client.get(f"{API}/cart", headers=h).json()
    assert cart["discount_cents"] == 180  # 20 % catégorie
    r = checkout(client, h, promo="bienvenue10")  # code insensible à la casse
    assert r.status_code == 201
    # 899 - 180 = 719 ; code -10 % = 72 → taxable 647
    assert r.json()["total_cents"] == 647 + tax_cents(647, 5000) + tax_cents(647, 9975)
    _, h2 = mk()
    fill_cart(client, h2, world["s1"].id, [(world["products"][2].id, 1)])
    assert checkout(client, h2, promo="BIENVENUE10").json()["code"] == "promo_exhausted"


def _prepare_buyers(db, world, n, product, qty=1, promo=None):
    users = []
    for i in range(n):
        u = make_user(db, email=f"buyer{i}@exemple.test")
        cart = Cart(user_id=u.id, store_id=world["s1"].id)
        cart.items.append(CartItem(product_id=product.id, quantity=qty))
        db.add(cart)
        users.append(u.id)
    db.commit()
    return users


def _attempt(user_id, promo=None):
    s = SessionLocal()
    try:
        user = s.get(User, user_id)
        order_svc.checkout(s, user, promo)
        return "ok"
    except Exception as exc:  # noqa: BLE001
        return getattr(exc, "code", type(exc).__name__)
    finally:
        s.close()


def test_concurrency_50_buyers_5_units(db, world):
    """A-D1 / A-ORD-04 : 50 paiements simultanés pour 5 unités → exactement 5 réussites."""
    p = world["products"][3]
    inv = db.get(Inventory, (p.id, world["s1"].id))
    inv.on_hand = 5
    db.add_all([])
    from app.models import StockMovement

    db.add(StockMovement(product_id=p.id, store_id=world["s1"].id, type="adjustment", quantity=-45, reason="test"))
    db.commit()
    users = _prepare_buyers(db, world, 50, p)
    with ThreadPoolExecutor(max_workers=50) as pool:
        results = list(pool.map(_attempt, users))
    assert results.count("ok") == 5, results
    assert results.count("insufficient_stock") == 45
    db.expire_all()
    inv = db.get(Inventory, (p.id, world["s1"].id))
    assert inv.reserved == 5 and inv.on_hand == 5 and inv.available == 0
    assert db.scalar(select(func.count()).select_from(Order).where(Order.status == "pending_payment")) == 5
    assert not inv_svc.ledger_mismatches(db) and not inv_svc.reserved_mismatches(db)


def test_promo_code_limit_under_concurrency(db, world):
    """A-ORD-10 : un code limité ne peut pas dépasser sa limite, même en concurrence."""
    now = utcnow()
    promo = Promotion(
        name="Code",
        type="fixed",
        value=100,
        scope="order",
        starts_at=now - timedelta(days=1),
        ends_at=now + timedelta(days=1),
    )
    db.add(promo)
    db.flush()
    db.add(PromoCode(code="LIMITE3", promotion_id=promo.id, max_uses=3))
    db.commit()
    users = _prepare_buyers(db, world, 20, world["products"][2])
    with ThreadPoolExecutor(max_workers=20) as pool:
        results = list(pool.map(lambda u: _attempt(u, "LIMITE3"), users))
    assert results.count("ok") == 3
    db.expire_all()
    assert db.scalar(select(PromoCode.used_count).where(PromoCode.code == "LIMITE3")) == 3
