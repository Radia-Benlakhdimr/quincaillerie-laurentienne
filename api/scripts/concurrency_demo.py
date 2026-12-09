"""Démonstration A-D1 contre une API EN COURS D'EXÉCUTION (local ou production).

    python -m scripts.concurrency_demo --api http://localhost:8000 --sku PER-1001 --store 1 --buyers 50

Prépare N clients vérifiés (directement en BD, environnement de démo seulement),
remet le stock du produit à 5 unités dans le magasin, puis lance N paiements
simultanés avec httpx/asyncio. Résultat attendu : exactement 5 réussites (201)
et N-5 refus 409 « insufficient_stock ».
"""

import argparse
import asyncio
import sys
import uuid
from pathlib import Path

import httpx
from sqlalchemy import select

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.core.security import create_access_token, hash_password, utcnow  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import Cart, CartItem, Inventory, Product, StockMovement, User  # noqa: E402


def prepare(sku: str, store: int, n: int, units: int) -> tuple[list[str], int]:
    db = SessionLocal()
    product = db.scalar(select(Product).where(Product.sku == sku))
    inv = db.get(Inventory, (product.id, store)) if product else None
    if inv is None:
        raise SystemExit("Produit ou magasin introuvable")
    if inv.reserved:
        raise SystemExit("Des réservations existent déjà sur ce produit ; choisissez-en un autre.")
    delta = units - inv.on_hand
    inv.on_hand = units
    db.add(
        StockMovement(
            product_id=product.id,
            store_id=store,
            type="adjustment",
            quantity=delta,
            reason="Préparation démonstration A-D1",
        )
    )
    tokens = []
    pw = hash_password(uuid.uuid4().hex)
    for _ in range(n):
        u = User(
            email=f"charge-{uuid.uuid4().hex[:10]}@demo.test",
            password_hash=pw,
            role="client",
            first_name="Charge",
            last_name="Test",
            email_verified_at=utcnow(),
        )
        db.add(u)
        db.flush()
        cart = Cart(user_id=u.id, store_id=store)
        cart.items.append(CartItem(product_id=product.id, quantity=1))
        db.add(cart)
        tokens.append(create_access_token(u.id, "client", False, []))
    db.commit()
    return tokens, product.id


async def run(api: str, tokens: list[str]) -> list[int]:
    async with httpx.AsyncClient(base_url=api, timeout=60) as client:

        async def one(tok: str) -> int:
            r = await client.post("/api/v1/checkout", json={}, headers={"Authorization": f"Bearer {tok}"})
            return r.status_code

        return await asyncio.gather(*(one(t) for t in tokens))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8000")
    ap.add_argument("--sku", default="PER-1001")
    ap.add_argument("--store", type=int, default=1)
    ap.add_argument("--buyers", type=int, default=50)
    ap.add_argument("--units", type=int, default=5)
    a = ap.parse_args()
    toks, _ = prepare(a.sku, a.store, a.buyers, a.units)
    codes = asyncio.run(run(a.api, toks))
    print({c: codes.count(c) for c in sorted(set(codes))})
    ok = codes.count(201)
    print("RÉUSSI" if ok == a.units else "ÉCHEC", f": {ok} commandes pour {a.units} unités, {a.buyers} acheteurs")
