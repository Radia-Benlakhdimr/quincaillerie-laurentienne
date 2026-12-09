"""Routes publiques du catalogue (module 2)."""

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.deps import CurrentUser, client_only
from app.core.errors import conflict, not_found
from app.db import get_db
from app.models import Order, OrderItem, Product, Review, Store
from app.schemas.catalog import AvailabilityOut, ProductDetailOut, ProductOut, ReviewIn, ReviewOut, StoreOut
from app.schemas.common import Page
from app.services import catalog

router = APIRouter(tags=["catalog"])


@router.get("/products", response_model=Page[ProductOut])
def products(
    page: int = Query(1, ge=1),
    size: int = Query(24, ge=1, le=50),
    category_id: int | None = None,
    brand: str | None = Query(None, max_length=80),
    min_price: int | None = Query(None, ge=0),
    max_price: int | None = Query(None, ge=0),
    store_id: int | None = None,
    in_stock: bool = False,
    sort: str = Query("relevance", pattern="^(relevance|price_asc|price_desc|name|name_en|newest)$"),
    q: str | None = Query(None, max_length=100),
    db: Session = Depends(get_db),
) -> Page[ProductOut]:
    items, total = catalog.list_products(
        db, page, size, q, category_id, brand, min_price, max_price, store_id, in_stock, sort
    )
    return Page(items=items, total=total, page=page, size=size)


@router.get("/search", response_model=Page[ProductOut])
def search(
    q: str = Query(..., min_length=1, max_length=100),
    page: int = Query(1, ge=1),
    size: int = Query(24, ge=1, le=50),
    db: Session = Depends(get_db),
) -> Page[ProductOut]:
    items, total = catalog.list_products(db, page, size, q=q)
    return Page(items=items, total=total, page=page, size=size)


@router.get("/products/{product_id}", response_model=ProductDetailOut)
def product_detail(product_id: int, db: Session = Depends(get_db)) -> ProductDetailOut:
    p = db.get(Product, product_id)
    if p is None or not p.is_active:
        raise not_found("product_not_found")
    out = ProductDetailOut.model_validate(p)
    out.availability = [AvailabilityOut(**a) for a in catalog.availability(db, p.id)]
    return out


@router.get("/products/{product_id}/availability", response_model=list[AvailabilityOut])
def product_availability(product_id: int, db: Session = Depends(get_db)) -> list[AvailabilityOut]:
    if db.get(Product, product_id) is None:
        raise not_found("product_not_found")
    return [AvailabilityOut(**a) for a in catalog.availability(db, product_id)]


@router.get("/products/{product_id}/also-bought", response_model=list[ProductOut])
def also_bought(product_id: int, db: Session = Depends(get_db)) -> list[Product]:
    """A-CAT-06 (Could) : cooccurrence dans les commandes payées."""
    from sqlalchemy import func

    other = OrderItem.__table__.alias("o2")
    rows = db.execute(
        select(other.c.product_id, func.count().label("n"))
        .select_from(OrderItem.__table__.join(other, OrderItem.order_id == other.c.order_id))
        .join(Order, Order.id == OrderItem.order_id)
        .where(
            OrderItem.product_id == product_id,
            other.c.product_id != product_id,
            Order.status.in_(("paid", "preparing", "ready_for_pickup", "picked_up")),
        )
        .group_by(other.c.product_id)
        .order_by(func.count().desc())
        .limit(4)
    ).all()
    ids = [r.product_id for r in rows]
    if not ids:
        return []
    prods = {p.id: p for p in db.scalars(select(Product).where(Product.id.in_(ids), Product.is_active.is_(True)))}
    return [prods[i] for i in ids if i in prods]


@router.get("/categories")
def categories(db: Session = Depends(get_db)) -> list[dict]:
    return catalog.category_tree(db)


@router.get("/brands", response_model=list[str])
def brands(db: Session = Depends(get_db)) -> list[str]:
    return catalog.brands(db)


@router.get("/stores", response_model=list[StoreOut])
def stores(db: Session = Depends(get_db)) -> list[Store]:
    return list(db.scalars(select(Store).order_by(Store.id)))


@router.get("/products/{product_id}/reviews", response_model=list[ReviewOut])
def reviews(product_id: int, db: Session = Depends(get_db)) -> list[Review]:
    return list(
        db.scalars(
            select(Review)
            .where(Review.product_id == product_id, Review.status == "approved")
            .order_by(Review.created_at.desc())
            .limit(50)
        )
    )


@router.post("/products/{product_id}/reviews", response_model=ReviewOut, status_code=201)
def add_review(
    product_id: int, body: ReviewIn, cu: CurrentUser = Depends(client_only), db: Session = Depends(get_db)
) -> Review:
    """A-CAT-05 : seulement pour un produit acheté et récupéré ; modéré avant publication.
    Le texte est stocké tel quel et échappé à l'affichage par React (jamais de innerHTML)."""
    bought = db.scalar(
        select(OrderItem.id)
        .join(Order, Order.id == OrderItem.order_id)
        .where(Order.user_id == cu.id, OrderItem.product_id == product_id, Order.status == "picked_up")
        .limit(1)
    )
    if bought is None:
        raise conflict("review_not_allowed", "Vous devez avoir acheté ce produit")
    if db.scalar(select(Review).where(Review.product_id == product_id, Review.user_id == cu.id)):
        raise conflict("review_exists", "Vous avez déjà évalué ce produit")
    r = Review(product_id=product_id, user_id=cu.id, rating=body.rating, comment=body.comment.strip())
    db.add(r)
    db.commit()
    return r
