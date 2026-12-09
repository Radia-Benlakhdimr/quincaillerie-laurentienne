"""Tableau de bord de la direction (A-ADM-03). Seules les commandes payées comptent.

Périodes en jours civils de Montréal (America/Toronto), quel que soit le fuseau du serveur ou du poste :
par défaut, les 30 derniers jours jusqu'à aujourd'hui inclus. Toutes les requêtes sont des chaînes SQL
constantes ; les valeurs (statuts, dates, limite) sont des paramètres liés.
"""

from datetime import date

from sqlalchemy import text
from sqlalchemy.orm import Session

SOLD_STATUSES = ["paid", "preparing", "ready_for_pickup", "picked_up"]

_SALES_BY_DAY = text(
    """
    SELECT (o.created_at AT TIME ZONE 'America/Toronto')::date AS day, s.name AS store,
           COUNT(*) AS orders, SUM(o.total_cents) AS total_cents
    FROM orders o JOIN stores s ON s.id = o.store_id
    WHERE o.status = ANY(:sold)
      AND (o.created_at AT TIME ZONE 'America/Toronto')::date
          BETWEEN COALESCE(CAST(:start AS date),
                           COALESCE(CAST(:end AS date), (now() AT TIME ZONE 'America/Toronto')::date) - 30)
              AND COALESCE(CAST(:end AS date), (now() AT TIME ZONE 'America/Toronto')::date)
    GROUP BY 1, 2 ORDER BY 1, 2
    """
)

_TOP_PRODUCTS = text(
    """
    SELECT p.id, p.sku, p.name_fr, p.name_en, SUM(i.quantity) AS units,
           SUM(i.quantity * i.unit_price_cents) AS revenue_cents
    FROM order_items i JOIN orders o ON o.id = i.order_id JOIN products p ON p.id = i.product_id
    WHERE o.status = ANY(:sold)
      AND (o.created_at AT TIME ZONE 'America/Toronto')::date
          BETWEEN COALESCE(CAST(:start AS date),
                           COALESCE(CAST(:end AS date), (now() AT TIME ZONE 'America/Toronto')::date) - 30)
              AND COALESCE(CAST(:end AS date), (now() AT TIME ZONE 'America/Toronto')::date)
    GROUP BY p.id ORDER BY units DESC, revenue_cents DESC LIMIT :limit
    """
)

_SUMMARY = text(
    """
    SELECT COUNT(*) AS n, COALESCE(SUM(o.total_cents), 0) AS total, COALESCE(AVG(o.total_cents), 0) AS avg
    FROM orders o
    WHERE o.status = ANY(:sold)
      AND (o.created_at AT TIME ZONE 'America/Toronto')::date
          BETWEEN COALESCE(CAST(:start AS date),
                           COALESCE(CAST(:end AS date), (now() AT TIME ZONE 'America/Toronto')::date) - 30)
              AND COALESCE(CAST(:end AS date), (now() AT TIME ZONE 'America/Toronto')::date)
    """
)

_LOW_STOCK = text(
    """
    SELECT p.sku, p.name_fr, p.name_en, s.name AS store, i.on_hand - i.reserved AS available, i.reorder_threshold
    FROM inventory i JOIN products p ON p.id = i.product_id JOIN stores s ON s.id = i.store_id
    WHERE i.on_hand - i.reserved <= i.reorder_threshold
    ORDER BY available ASC LIMIT 50
    """
)


def _params(start: date | None, end: date | None) -> dict:
    return {"sold": SOLD_STATUSES, "start": start, "end": end}


def sales_by_day(db: Session, start: date | None, end: date | None) -> list[dict]:
    rows = db.execute(_SALES_BY_DAY, _params(start, end))
    return [
        {"day": r.day.isoformat(), "store": r.store, "orders": r.orders, "total_cents": int(r.total_cents)}
        for r in rows
    ]


def top_products(db: Session, start: date | None, end: date | None, limit: int = 10) -> list[dict]:
    rows = db.execute(_TOP_PRODUCTS, _params(start, end) | {"limit": limit})
    return [dict(r._mapping) | {"units": int(r.units), "revenue_cents": int(r.revenue_cents)} for r in rows]


def summary(db: Session, start: date | None, end: date | None) -> dict:
    r = db.execute(_SUMMARY, _params(start, end)).one()
    by_status = db.execute(text("SELECT status, COUNT(*) FROM orders GROUP BY status")).all()
    low = db.execute(_LOW_STOCK).all()
    return {
        "orders": r.n,
        "revenue_cents": int(r.total),
        "average_basket_cents": int(round(float(r.avg))),
        "orders_by_status": {s: c for s, c in by_status},
        "low_stock": [dict(x._mapping) for x in low],
    }
