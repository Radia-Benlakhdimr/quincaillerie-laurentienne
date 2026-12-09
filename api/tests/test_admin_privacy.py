"""Modules 6 et 7 — administration, audit, rapports, Loi 25."""

from datetime import UTC, datetime

from sqlalchemy import select

from app.models import AuditLog, Order, User
from tests.conftest import PASSWORD
from tests.helpers import buy

API = "/api/v1"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 100


def test_product_crud_with_audit(client, db, mk, world):
    _, adm = mk("admin")
    body = {
        "sku": "NEW-001",
        "name_fr": "Scie à onglets",
        "name_en": "Miter saw",
        "brand": "DeWalt",
        "category_id": world["cat"].id,
        "price_cents": 39999,
    }
    r = client.post(f"{API}/admin/products", json=body, headers=adm)
    assert r.status_code == 201
    pid = r.json()["id"]
    assert client.post(f"{API}/admin/products", json=body, headers=adm).json()["code"] == "sku_exists"
    client.patch(f"{API}/admin/products/{pid}", json={"price_cents": 34999}, headers=adm)
    log = db.scalar(select(AuditLog).where(AuditLog.action == "product.update"))
    assert log.before == {"price_cents": 39999} and log.after == {"price_cents": 34999}
    client.delete(f"{API}/admin/products/{pid}", headers=adm)
    assert client.get(f"{API}/products/{pid}").status_code == 404
    audit = client.get(f"{API}/admin/audit", params={"action": "product"}, headers=adm).json()
    assert audit["total"] == 3


def test_image_upload_validates_real_type(client, mk, world):
    _, adm = mk("admin")
    pid = world["products"][0].id
    fake = client.post(
        f"{API}/admin/products/{pid}/images",
        headers=adm,
        files={"file": ("photo.png", b"<script>alert(1)</script>", "image/png")},
    )
    assert fake.json()["code"] == "file_type"
    big = client.post(
        f"{API}/admin/products/{pid}/images",
        headers=adm,
        files={"file": ("big.png", PNG + b"\x00" * 3_000_000, "image/png")},
    )
    assert big.json()["code"] == "file_too_large"
    ok = client.post(f"{API}/admin/products/{pid}/images", headers=adm, files={"file": ("x.png", PNG, "image/png")})
    assert ok.status_code == 200 and ok.json()["images"][-1]["url"].endswith(".png")


def test_staff_user_management(client, db, mk, world):
    _, adm = mk("admin")
    body = {
        "email": "nouveau.commis@exemple.test",
        "first_name": "Léa",
        "last_name": "Roy",
        "role": "clerk",
        "store_ids": [world["s1"].id],
        "temporary_password": "Temporaire-Solide-2026",
    }
    r = client.post(f"{API}/admin/users", json=body, headers=adm)
    assert r.status_code == 201 and r.json()["store_ids"] == [world["s1"].id]
    uid = r.json()["id"]
    r = client.patch(f"{API}/admin/users/{uid}", json={"role": "manager", "store_ids": [world["s2"].id]}, headers=adm)
    assert r.json()["role"] == "manager" and r.json()["store_ids"] == [world["s2"].id]
    client.patch(f"{API}/admin/users/{uid}", json={"is_active": False}, headers=adm)
    assert (
        client.post(
            f"{API}/auth/login", json={"email": body["email"], "password": body["temporary_password"]}
        ).status_code
        == 401
    )
    assert db.get(User, __import__("uuid").UUID(uid)) is not None  # jamais supprimé
    roles = [a.action for a in db.scalars(select(AuditLog).where(AuditLog.entity == "user"))]
    assert "user.create_staff" in roles and roles.count("user.update") == 2


def test_promotion_admin(client, mk, world):
    _, adm = mk("admin")
    body = {
        "name": "Hiver",
        "type": "percent",
        "value": 1500,
        "scope": "category",
        "category_id": world["cat"].id,
        "starts_at": "2026-01-01T00:00:00Z",
        "ends_at": "2030-01-01T00:00:00Z",
    }
    assert client.post(f"{API}/admin/promotions", json=body, headers=adm).status_code == 201
    body2 = body | {"scope": "order", "code": "HIVER5", "max_uses": 5, "category_id": None}
    r = client.post(f"{API}/admin/promotions", json=body2, headers=adm)
    assert r.json()["code"] == "HIVER5"
    assert len(client.get(f"{API}/admin/promotions", headers=adm).json()) == 2


def test_reports(client, mk, world):
    _, adm = mk("admin")
    _, ch = mk()
    buy(client, ch, world["s1"].id, [(world["products"][0].id, 2)])
    s = client.get(f"{API}/admin/reports/summary", headers=adm).json()
    assert s["orders"] == 1 and s["revenue_cents"] > 0 and s["orders_by_status"]["paid"] == 1
    top = client.get(f"{API}/admin/reports/top-products", headers=adm).json()
    assert top[0]["sku"] == "PER-1" and top[0]["units"] == 2
    assert client.get(f"{API}/admin/reports/sales-by-day", headers=adm).json()[0]["orders"] == 1


def test_reports_use_montreal_calendar_days(client, mk, world, db):
    """22 h 30 à Montréal le 9 mars = 03 h 30 UTC le 10 mars : la vente compte pour le 9 mars."""
    _, adm = mk("admin")
    _, ch = mk()
    buy(client, ch, world["s1"].id, [(world["products"][0].id, 1)])
    order = db.scalar(select(Order))
    order.created_at = datetime(2026, 3, 10, 3, 30, tzinfo=UTC)
    db.commit()
    day = {"start": "2026-03-09", "end": "2026-03-09"}
    nxt = {"start": "2026-03-10", "end": "2026-03-10"}
    assert client.get(f"{API}/admin/reports/summary", params=day, headers=adm).json()["orders"] == 1
    assert client.get(f"{API}/admin/reports/summary", params=nxt, headers=adm).json()["orders"] == 0
    rows = client.get(f"{API}/admin/reports/sales-by-day", params=day, headers=adm).json()
    assert rows[0]["day"] == "2026-03-09"


def test_export_personal_data(client, mk, world):
    _, ch = mk()
    buy(client, ch, world["s1"].id, [(world["products"][0].id, 1)])
    r = client.get(f"{API}/me/export", headers=ch)
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    data = r.json()
    assert data["profile"]["email"] and len(data["orders"]) == 1 and "consents" in data


def test_delete_account_anonymizes_but_keeps_orders(client, db, mk, world):
    u, ch = mk(email="supprime@exemple.test")
    oid = buy(client, ch, world["s1"].id, [(world["products"][0].id, 1)])
    assert (
        client.post(
            f"{API}/me/delete-request", json={"password": "mauvais", "confirm": "SUPPRIMER"}, headers=ch
        ).status_code
        == 401
    )
    r = client.post(f"{API}/me/delete-request", json={"password": PASSWORD, "confirm": "SUPPRIMER"}, headers=ch)
    assert r.status_code == 200
    db.expire_all()
    u = db.get(User, u.id)
    assert u.email.endswith("@anonymized.invalid") and u.first_name is None and u.last_name is None
    assert not u.is_active
    order = db.get(Order, __import__("uuid").UUID(oid))
    assert order is not None and order.total_cents > 0 and order.customer_last_name is None
    assert (
        client.post(f"{API}/auth/login", json={"email": "supprime@exemple.test", "password": PASSWORD}).status_code
        == 401
    )
    assert client.get(f"{API}/me", headers=ch).status_code == 401


def test_marketing_consent_history(client, mk):
    _, ch = mk()
    client.put(f"{API}/me", json={"marketing_opt_in": True}, headers=ch)
    client.put(f"{API}/me", json={"marketing_opt_in": False}, headers=ch)
    consents = client.get(f"{API}/me/consents", headers=ch).json()
    marketing = [c for c in consents if c["type"] == "marketing"]
    assert len(marketing) == 1 and marketing[0]["revoked_at"] is not None
