"""Tableau de bord de la direction (A-ADM-03). Seules les commandes payées comptent."""

from datetime import date, datetime, time, timedelta

from sqlalchemy import text
from sqlalchemy.orm import Session

SOLD = "('paid','preparing','ready_for_pickup','picked_up')"


def _range(start: date | None, end: date | None) -> tuple[datetime, datetime]:
    end = end or date.today()
    start = start or end - timedelta(days=30)
    return datetime.combine(start, time.min), datetime.combine(end + timedelta(days=1), time.min)


def sales_by_day(db: Session, start: date | None, end: date | None) -> list[dict]:
    a, b = _range(start, end)
    rows = db.execute(
        text(
            f"""
            SELECT (o.created_at AT TIME ZONE 'America/Toronto')::date AS day, s.name AS store,
                   COUNT(*) AS orders, SUM(o.total_cents) AS total_cents
            FROM orders o JOIN stores s ON s.id = o.store_id
            WHERE o.status IN {SOLD} AND o.created_at >= :a AND o.created_at < :b
            GROUP BY 1, 2 ORDER BY 1, 2
            """
        ),
        {"a": a, "b": b},
    )
    return [
        {"day": r.day.isoformat(), "store": r.store, "orders": r.orders, "total_cents": int(r.total_cents)}
        for r in rows
    ]


def top_products(db: Session, start: date | None, end: date | None, limit: int = 10) -> list[dict]:
    a, b = _range(start, end)
    rows = db.execute(
        text(
            f"""
            SELECT p.id, p.sku, p.name_fr, p.name_en, SUM(i.quantity) AS units,
                   SUM(i.quantity * i.unit_price_cents) AS revenue_cents
            FROM order_items i JOIN orders o ON o.id = i.order_id JOIN products p ON p.id = i.product_id
            WHERE o.status IN {SOLD} AND o.created_at >= :a AND o.created_at < :b
            GROUP BY p.id ORDER BY units DESC, revenue_cents DESC LIMIT :limit
            """
        ),
        {"a": a, "b": b, "limit": limit},
    )
    return [dict(r._mapping) | {"units": int(r.units), "revenue_cents": int(r.revenue_cents)} for r in rows]


def summary(db: Session, start: date | None, end: date | None) -> dict:
    a, b = _range(start, end)
    r = db.execute(
        text(
            f"""SELECT COUNT(*) AS n, COALESCE(SUM(total_cents),0) AS total, COALESCE(AVG(total_cents),0) AS avg
                FROM orders WHERE status IN {SOLD} AND created_at >= :a AND created_at < :b"""
        ),
        {"a": a, "b": b},
    ).one()
    by_status = db.execute(text("SELECT status, COUNT(*) FROM orders GROUP BY status")).all()
    low = db.execute(
        text(
            """SELECT p.sku, p.name_fr, p.name_en, s.name AS store, i.on_hand - i.reserved AS available,
                      i.reorder_threshold
               FROM inventory i JOIN products p ON p.id = i.product_id JOIN stores s ON s.id = i.store_id
               WHERE i.on_hand - i.reserved <= i.reorder_threshold
               ORDER BY available ASC LIMIT 50"""
        )
    ).all()
    return {
        "orders": r.n,
        "revenue_cents": int(r.total),
        "average_basket_cents": int(round(float(r.avg))),
        "orders_by_status": {s: c for s, c in by_status},
        "low_stock": [dict(x._mapping) for x in low],
    }
