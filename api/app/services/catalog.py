"""Catalogue et recherche plein texte bilingue (module 2)."""

import re

from sqlalchemy import Select, and_, func, select, text
from sqlalchemy.orm import Session

from app.models import Category, Inventory, Product, Store
from app.services.inventory import availability_label

_TERM = re.compile(r"[\w-]+", re.UNICODE)


def _terms(q: str) -> list[str]:
    return [t for t in _TERM.findall(q.lower()) if len(t) > 1][:8]


def search_condition(q: str, mode: str = "and"):
    """Condition FR + EN + simple (SKU, marque), insensible aux accents (A-CAT-03).

    « perceuse » : racinisation française ; « drill » : anglaise ; « equerre » : unaccent.
    Le préfixe `:*` permet aussi la recherche pendant la frappe (« perc » → perceuse).
    """
    terms = _terms(q)
    if not terms:
        return None
    joiner = " & " if mode == "and" else " | "
    cleaned = [c for c in (re.sub(r"[^\w]", "", t) for t in terms) if c]
    tsq = joiner.join(f"{c}:*" for c in cleaned)
    if not tsq:
        return None
    tq = (
        func.to_tsquery("french", func.f_unaccent(tsq))
        .op("||")(func.to_tsquery("english", func.f_unaccent(tsq)))
        .op("||")(func.to_tsquery("simple", func.f_unaccent(tsq)))
    )
    return Product.search_vector.op("@@")(tq), func.ts_rank(Product.search_vector, tq)


def category_descendants(db: Session, category_id: int) -> list[int]:
    rows = db.execute(
        text(
            """WITH RECURSIVE t AS (SELECT id FROM categories WHERE id = :c
                 UNION ALL SELECT c.id FROM categories c JOIN t ON c.parent_id = t.id)
               SELECT id FROM t"""
        ),
        {"c": category_id},
    )
    return [r.id for r in rows]


def list_products(
    db: Session,
    page: int,
    size: int,
    q: str | None = None,
    category_id: int | None = None,
    brand: str | None = None,
    min_price: int | None = None,
    max_price: int | None = None,
    store_id: int | None = None,
    in_stock: bool = False,
    sort: str = "relevance",
    include_inactive: bool = False,
) -> tuple[list[Product], int]:
    stmt: Select = select(Product)
    conds = []
    if not include_inactive:
        conds.append(Product.is_active.is_(True))
    rank = None
    if q:
        sc = search_condition(q)
        if sc is None:
            return [], 0
        cond, rank = sc
        conds.append(cond)
    if category_id:
        conds.append(Product.category_id.in_(category_descendants(db, category_id)))
    if brand:
        conds.append(func.lower(Product.brand) == brand.lower())
    if min_price is not None:
        conds.append(Product.price_cents >= min_price)
    if max_price is not None:
        conds.append(Product.price_cents <= max_price)
    if store_id and in_stock:
        stmt = stmt.join(Inventory, and_(Inventory.product_id == Product.id, Inventory.store_id == store_id))
        conds.append(Inventory.on_hand - Inventory.reserved > 0)
    stmt = stmt.where(*conds)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    order = {
        "price_asc": [Product.price_cents.asc(), Product.id],
        "price_desc": [Product.price_cents.desc(), Product.id],
        "name": [Product.name_fr.asc(), Product.id],
        "name_en": [Product.name_en.asc(), Product.id],
        "newest": [Product.created_at.desc(), Product.id.desc()],
    }.get(sort)
    if order is None:
        order = [rank.desc(), Product.id] if rank is not None else [Product.id]
    items = db.scalars(stmt.order_by(*order).offset((page - 1) * size).limit(size)).all()
    return list(items), total


def availability(db: Session, product_id: int) -> list[dict]:
    stores = db.scalars(select(Store).order_by(Store.id)).all()
    inv = {i.store_id: i for i in db.scalars(select(Inventory).where(Inventory.product_id == product_id))}
    return [
        {
            "store_id": s.id,
            "store_code": s.code,
            "store_name": s.name,
            "status": availability_label(inv.get(s.id)),
            # Quantité exacte non divulguée au public : seulement l'état (« Stock faible », etc.)
        }
        for s in stores
    ]


def availability_map(db: Session, product_ids: list[int], store_id: int) -> dict[int, Inventory]:
    if not product_ids:
        return {}
    return {
        i.product_id: i
        for i in db.scalars(
            select(Inventory).where(Inventory.store_id == store_id, Inventory.product_id.in_(product_ids))
        )
    }


def category_tree(db: Session) -> list[dict]:
    cats = db.scalars(select(Category).order_by(Category.name_fr)).all()
    nodes = {
        c.id: {
            "id": c.id,
            "slug": c.slug,
            "name_fr": c.name_fr,
            "name_en": c.name_en,
            "parent_id": c.parent_id,
            "children": [],
        }
        for c in cats
    }
    roots = []
    for c in cats:
        (nodes[c.parent_id]["children"] if c.parent_id in nodes else roots).append(nodes[c.id])
    return roots


def brands(db: Session) -> list[str]:
    return list(db.scalars(select(Product.brand).where(Product.is_active.is_(True)).distinct().order_by(Product.brand)))


def best_match(db: Session, q: str) -> Product | None:
    sc = search_condition(q, mode="or")
    if sc is None:
        return None
    cond, rank = sc
    return db.scalar(select(Product).where(Product.is_active.is_(True), cond).order_by(rank.desc()).limit(1))
