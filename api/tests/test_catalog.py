"""Module 2 — A-CAT-01 à 04."""

API = "/api/v1"


def test_pagination_bounded(client, world):
    assert client.get(f"{API}/products", params={"size": 51}).status_code == 422
    r = client.get(f"{API}/products", params={"size": 2, "page": 1}).json()
    assert r["total"] == 4 and len(r["items"]) == 2


def test_search_bilingual_and_accent_insensitive(client, world):
    def names(q):
        return [p["sku"] for p in client.get(f"{API}/search", params={"q": q}).json()["items"]]

    assert "PER-1" in names("perceuse")
    assert "PER-1" in names("perceuses")  # racinisation française
    assert "PER-1" in names("drill")
    assert "MES-1" in names("equerre")  # sans accent
    assert "MES-1" in names("ÉQUERRE")
    assert names("dewalt") == ["PER-1"]
    assert names("zzzzzz") == []


def test_availability_computed_not_stored(client, db, world):
    from app.models import Inventory

    p = world["products"][0]
    inv = db.get(Inventory, (p.id, world["s2"].id))
    inv.on_hand, inv.reserved = 6, 3  # disponible 3 ≤ seuil 5 → stock faible
    db.commit()
    av = {a["store_code"]: a["status"] for a in client.get(f"{API}/products/{p.id}").json()["availability"]}
    assert av == {"SJ": "in_stock", "MT": "low_stock"}
    inv.reserved = 6
    db.commit()
    av = {a["store_code"]: a["status"] for a in client.get(f"{API}/products/{p.id}/availability").json()}
    assert av["MT"] == "out_of_stock"


def test_filters_and_sort(client, world):
    r = client.get(f"{API}/products", params={"min_price": 1000, "max_price": 2000, "sort": "price_asc"}).json()
    assert [p["sku"] for p in r["items"]] == ["ANC-1", "MES-1"]
    r = client.get(f"{API}/products", params={"brand": "dewalt"}).json()
    assert r["total"] == 1
    r = client.get(f"{API}/products", params={"category_id": world["cat"].id}).json()
    assert r["total"] == 4


def test_categories_stores_brands(client, world):
    assert client.get(f"{API}/categories").json()[0]["slug"] == "perceuses"
    assert len(client.get(f"{API}/stores").json()) == 2
    assert "DeWalt" in client.get(f"{API}/brands").json()


def test_inactive_product_hidden(client, db, world):
    p = world["products"][0]
    p.is_active = False
    db.commit()
    assert client.get(f"{API}/products/{p.id}").status_code == 404
    assert client.get(f"{API}/products").json()["total"] == 3
