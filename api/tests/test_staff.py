"""Modules 4 et 5 — cueillette (A-PCK-*), stocks (A-INV-*), IDOR (A-D4)."""

import uuid
from datetime import timedelta

import pytest

from app.core.security import utcnow
from app.models import Inventory, Order
from app.services import inventory as inv_svc
from app.services import pickup
from tests.helpers import buy

API = "/api/v1"


@pytest.fixture
def ready_order(client, db, mk, world):
    cu, ch = mk(last_name="Gagnon")
    _, clerk = mk("clerk", [world["s1"]])
    oid = buy(client, ch, world["s1"].id, [(world["products"][0].id, 1), (world["products"][1].id, 2)])
    r = client.post(f"{API}/staff/orders/{oid}/ready", headers=clerk)
    assert r.status_code == 200 and r.json()["status"] == "ready_for_pickup"
    token = client.get(f"{API}/orders/{oid}/pickup-qr", headers=ch).json()["token"]
    return {"oid": oid, "client": ch, "clerk": clerk, "token": token}


def test_preparation_flow_and_ready_email(client, db, mk, world):
    from app.services import email as email_svc

    _, ch = mk()
    _, clerk = mk("clerk", [world["s1"]])
    oid = buy(client, ch, world["s1"].id, [(world["products"][0].id, 1)])
    lst = client.get(
        f"{API}/staff/orders", params={"store": world["s1"].id, "status": "to_prepare"}, headers=clerk
    ).json()
    assert lst["total"] == 1
    item_id = lst["items"][0]["items"][0]["id"]
    r = client.post(f"{API}/staff/orders/{oid}/items/{item_id}/prepared", json={"prepared": True}, headers=clerk)
    assert r.json()["status"] == "preparing" and r.json()["items"][0]["prepared"]
    client.post(f"{API}/staff/orders/{oid}/ready", headers=clerk)
    assert any(m.kind == "order_ready" for m in email_svc.OUTBOX)
    assert any(m.kind == "order_confirmed" for m in email_svc.OUTBOX)


def test_pickup_by_qr_once(client, ready_order, world):
    body = {"store_id": world["s1"].id, "token": ready_order["token"]}
    r = client.post(f"{API}/staff/pickups/validate", json=body, headers=ready_order["clerk"])
    assert r.status_code == 200 and r.json()["status"] == "picked_up"
    again = client.post(f"{API}/staff/pickups/validate", json=body, headers=ready_order["clerk"])
    assert again.status_code == 409 and again.json()["code"] == "pickup_already_done"
    assert again.json()["by"] and again.json()["picked_up_at"]


def test_pickup_token_cannot_be_forged_or_modified(client, ready_order, world):
    tok = ready_order["token"]
    prefix, body, sig = tok.split(".")
    import json

    from app.core.security import b64url, b64url_decode

    data = json.loads(b64url_decode(body))
    data["s"] = world["s2"].id  # tenter de changer de magasin
    forged = f"{prefix}.{b64url(json.dumps(data).encode())}.{sig}"
    r = client.post(
        f"{API}/staff/pickups/validate",
        json={"store_id": world["s1"].id, "token": forged},
        headers=ready_order["clerk"],
    )
    assert r.json()["code"] == "pickup_token_forged"
    r = client.post(
        f"{API}/staff/pickups/validate",
        json={"store_id": world["s1"].id, "token": tok[:-2] + "xx"},
        headers=ready_order["clerk"],
    )
    assert r.json()["code"] == "pickup_token_forged"
    r = client.post(
        f"{API}/staff/pickups/validate",
        json={"store_id": world["s1"].id, "token": "n'importe quoi"},
        headers=ready_order["clerk"],
    )
    assert r.status_code == 400


def test_pickup_manual_number_and_last_name(client, db, ready_order, world):
    number = db.get(Order, uuid.UUID(ready_order["oid"])).number
    bad = client.post(
        f"{API}/staff/pickups/validate",
        json={"store_id": world["s1"].id, "order_number": number, "last_name": "Autre"},
        headers=ready_order["clerk"],
    )
    assert bad.status_code == 404
    ok = client.post(
        f"{API}/staff/pickups/validate",
        json={"store_id": world["s1"].id, "order_number": number.lower(), "last_name": "gagnon"},
        headers=ready_order["clerk"],
    )
    assert ok.status_code == 200


def test_clerk_of_other_store_cannot_validate(client, mk, ready_order, world):
    """A-D4 : le commis du magasin 2 ne peut pas valider une cueillette du magasin 1."""
    _, clerk2 = mk("clerk", [world["s2"]])
    r = client.post(
        f"{API}/staff/pickups/validate",
        json={"store_id": world["s1"].id, "token": ready_order["token"]},
        headers=clerk2,
    )
    assert r.status_code == 403 and r.json()["code"] == "store_forbidden"
    # même en déclarant son propre magasin : la commande appartient à un autre magasin
    r = client.post(
        f"{API}/staff/pickups/validate",
        json={"store_id": world["s2"].id, "token": ready_order["token"]},
        headers=clerk2,
    )
    assert r.status_code == 409 and r.json()["code"] == "pickup_wrong_store"
    assert client.get(f"{API}/staff/orders/{ready_order['oid']}", headers=clerk2).status_code == 404
    assert client.get(f"{API}/staff/orders", params={"store": world["s1"].id}, headers=clerk2).status_code == 403


def test_client_cannot_read_other_client_order(client, mk, world):
    """A-D4 : le client A ne lit pas la commande de B (404, pas d'indice d'existence)."""
    _, a = mk()
    _, b = mk()
    oid = buy(client, b, world["s1"].id, [(world["products"][0].id, 1)])
    assert client.get(f"{API}/orders/{oid}", headers=a).status_code == 404
    assert client.get(f"{API}/orders/{uuid.uuid4()}", headers=a).status_code == 404
    assert client.post(f"{API}/orders/{oid}/cancel", headers=a).status_code == 404
    assert client.get(f"{API}/orders/{oid}/pickup-qr", headers=a).status_code == 404
    assert client.get(f"{API}/orders", headers=a).json()["total"] == 0


def test_expired_pickup_token(ready_order, db):
    o = db.get(Order, uuid.UUID(ready_order["oid"]))
    o.pickup_expires_at = utcnow() - timedelta(days=1)
    with pytest.raises(pickup.PickupTokenError) as e:
        pickup.parse(pickup.build(o))
    assert e.value.code == "pickup_token_expired"


def test_overdue_pickups_and_manager_cancel(client, db, mk, ready_order, world):
    o = db.get(Order, uuid.UUID(ready_order["oid"]))
    o.ready_at = utcnow() - timedelta(days=8)
    db.commit()
    _, mgr = mk("manager", [world["s1"]])
    dash = client.get(f"{API}/staff/dashboard", params={"store_id": world["s1"].id}, headers=mgr).json()
    assert dash["overdue_pickups"] == 1
    lst = client.get(f"{API}/staff/orders", params={"store": world["s1"].id, "status": "overdue"}, headers=mgr).json()
    assert lst["items"][0]["overdue"] is True
    # Le commis ne peut pas annuler ; le gérant oui (rembourse et remet en stock)
    assert (
        client.post(
            f"{API}/staff/orders/{o.id}/cancel", json={"reason": "Non récupérée"}, headers=ready_order["clerk"]
        ).status_code
        == 403
    )
    r = client.post(f"{API}/staff/orders/{o.id}/cancel", json={"reason": "Non récupérée après 7 jours"}, headers=mgr)
    assert r.json()["status"] == "refunded"
    db.expire_all()
    assert db.get(Inventory, (world["products"][0].id, world["s1"].id)).on_hand == 50
    assert not inv_svc.ledger_mismatches(db)


def test_receive_and_ledger(client, db, mk, world):
    _, mgr = mk("manager", [world["s1"]])
    _, clerk = mk("clerk", [world["s1"]])
    body = {
        "store_id": world["s1"].id,
        "reference": "BL-2026-001",
        "lines": [{"sku": "PER-1", "quantity": 12}, {"product_id": world["products"][1].id, "quantity": 3}],
    }
    assert client.post(f"{API}/staff/inventory/receive", json=body, headers=clerk).status_code == 403
    assert client.post(f"{API}/staff/inventory/receive", json=body, headers=mgr).status_code == 200
    db.expire_all()
    assert db.get(Inventory, (world["products"][0].id, world["s1"].id)).on_hand == 62
    assert inv_svc.ledger_mismatches(db) == []
    mv = client.get(
        f"{API}/staff/inventory/{world['products'][0].id}/movements", params={"store_id": world["s1"].id}, headers=clerk
    ).json()
    assert mv["items"][0]["type"] == "reception" and mv["items"][0]["quantity"] == 12


def test_adjustment_threshold_requires_manager(client, db, mk, world):
    u_clerk, clerk = mk("clerk", [world["s1"]])
    _, mgr = mk("manager", [world["s1"]])
    p = world["products"][3]  # 11,99 $
    small = client.post(
        f"{API}/staff/inventory/adjust",
        json={"store_id": world["s1"].id, "product_id": p.id, "delta": -2, "reason": "Bris"},
        headers=clerk,
    )
    assert small.json()["status"] == "applied"
    missing_reason = client.post(
        f"{API}/staff/inventory/adjust",
        json={"store_id": world["s1"].id, "product_id": p.id, "delta": -2, "reason": ""},
        headers=clerk,
    )
    assert missing_reason.status_code == 422
    big = client.post(
        f"{API}/staff/inventory/adjust",
        json={"store_id": world["s1"].id, "product_id": p.id, "delta": -25, "reason": "Inventaire"},
        headers=clerk,
    ).json()
    assert big["status"] == "pending_approval"
    db.expire_all()
    assert db.get(Inventory, (p.id, world["s1"].id)).on_hand == 48  # pas encore appliqué
    pending = client.get(f"{API}/staff/inventory/adjustments", params={"store_id": world["s1"].id}, headers=mgr).json()
    assert len(pending) == 1
    ok = client.post(f"{API}/staff/inventory/adjustments/{big['request_id']}/approve", headers=mgr)
    assert ok.json()["on_hand"] == 23
    assert inv_svc.ledger_mismatches(db) == []


def test_adjustment_cannot_go_below_reserved(client, db, mk, world):
    _, ch = mk()
    _, mgr = mk("manager", [world["s2"]])
    p = world["products"][0]
    from tests.helpers import checkout, fill_cart

    fill_cart(client, ch, world["s2"].id, [(p.id, 8)])
    checkout(client, ch)
    r = client.post(
        f"{API}/staff/inventory/adjust",
        json={"store_id": world["s2"].id, "product_id": p.id, "delta": -5, "reason": "Perte"},
        headers=mgr,
    )
    assert r.json()["code"] == "adjustment_below_reserved"


def test_inventory_list_and_low_stock_csv(client, db, mk, world):
    _, clerk = mk("clerk", [world["s2"]])
    inv = db.get(Inventory, (world["products"][0].id, world["s2"].id))
    inv.reorder_threshold = 20
    db.commit()
    lst = client.get(
        f"{API}/staff/inventory", params={"store_id": world["s2"].id, "low_stock": True}, headers=clerk
    ).json()
    assert lst["total"] >= 1 and lst["items"][0]["status"] == "low_stock"
    csv = client.get(f"{API}/staff/inventory/low-stock.csv", params={"store_id": world["s2"].id}, headers=clerk)
    assert csv.status_code == 200 and "PER-1" in csv.text and csv.headers["content-type"].startswith("text/csv")
    assert client.get(f"{API}/staff/inventory", params={"store_id": world["s1"].id}, headers=clerk).status_code == 403


def test_return_within_30_days(client, db, mk, ready_order, world):
    client.post(
        f"{API}/staff/pickups/validate",
        json={"store_id": world["s1"].id, "token": ready_order["token"]},
        headers=ready_order["clerk"],
    )
    order = client.get(f"{API}/staff/orders/{ready_order['oid']}", headers=ready_order["clerk"]).json()
    line = order["items"][0]
    r = client.post(
        f"{API}/staff/orders/{ready_order['oid']}/return",
        json={"lines": [{"item_id": line["id"], "quantity": line["quantity"], "resellable": True}]},
        headers=ready_order["clerk"],
    )
    assert r.json()["status"] == "refunded"
    assert inv_svc.ledger_mismatches(db) == []
