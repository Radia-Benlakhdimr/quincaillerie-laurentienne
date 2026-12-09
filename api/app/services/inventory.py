"""Stocks par magasin + grand livre des mouvements (module 5, A-INV-01 à 05).

Chaque fonction qui change une quantité :
1. verrouille la ligne `inventory` (SELECT ... FOR UPDATE),
2. modifie on_hand / reserved,
3. ajoute un `stock_movements` (jamais modifié ni supprimé).
"""

import uuid

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.errors import ApiError, bad_request, conflict
from app.models import Inventory, Product, StockMovement
from app.models.inventory import ON_HAND_TYPES


def availability_label(inv: Inventory | None) -> str:
    if inv is None or inv.available <= 0:
        return "out_of_stock"
    if inv.available <= inv.reorder_threshold:
        return "low_stock"
    return "in_stock"


def lock_rows(db: Session, store_id: int, product_ids: list[int]) -> dict[int, Inventory]:
    """Verrouille les lignes dans un ordre fixe (product_id croissant) : évite les interblocages."""
    rows = db.scalars(
        select(Inventory)
        .where(Inventory.store_id == store_id, Inventory.product_id.in_(sorted(set(product_ids))))
        .order_by(Inventory.product_id)
        .with_for_update()
    ).all()
    return {r.product_id: r for r in rows}


def _move(
    db: Session,
    inv: Inventory,
    type_: str,
    qty: int,
    actor_id: uuid.UUID | None,
    reason: str | None = None,
    order_id: uuid.UUID | None = None,
) -> None:
    db.add(
        StockMovement(
            product_id=inv.product_id,
            store_id=inv.store_id,
            type=type_,
            quantity=qty,
            reason=reason,
            actor_id=actor_id,
            order_id=order_id,
        )
    )
    inv.version += 1


def reserve(db: Session, inv: Inventory, qty: int, order_id: uuid.UUID, actor_id: uuid.UUID | None) -> None:
    if inv.available < qty:
        raise conflict("insufficient_stock", "Stock insuffisant", {"product_id": inv.product_id})
    inv.reserved += qty
    _move(db, inv, "reservation", qty, actor_id, order_id=order_id)


def release(db: Session, inv: Inventory, qty: int, order_id: uuid.UUID, reason: str) -> None:
    inv.reserved = max(0, inv.reserved - qty)
    _move(db, inv, "release", qty, None, reason=reason, order_id=order_id)


def commit_sale(db: Session, inv: Inventory, qty: int, order_id: uuid.UUID) -> None:
    """La réservation devient une vente : on_hand et reserved diminuent ensemble."""
    inv.reserved -= qty
    inv.on_hand -= qty
    _move(db, inv, "sale", -qty, None, order_id=order_id)


def restock_return(
    db: Session, inv: Inventory, qty: int, order_id: uuid.UUID, actor_id: uuid.UUID | None, reason: str
) -> None:
    inv.on_hand += qty
    _move(db, inv, "return", qty, actor_id, reason=reason, order_id=order_id)


def receive(db: Session, store_id: int, lines: list[tuple[int, int]], actor_id: uuid.UUID, reference: str) -> int:
    if not lines:
        raise bad_request("empty_reception", "Aucune ligne")
    ids = [pid for pid, _ in lines]
    rows = lock_rows(db, store_id, ids)
    for pid, qty in lines:
        if qty <= 0:
            raise bad_request("invalid_quantity", "Quantité invalide", {"product_id": pid})
        inv = rows.get(pid)
        if inv is None:
            if db.get(Product, pid) is None:
                raise bad_request("unknown_product", "Produit inconnu", {"product_id": pid})
            inv = Inventory(product_id=pid, store_id=store_id, on_hand=0, reserved=0, reorder_threshold=5)
            db.add(inv)
            db.flush()
            rows[pid] = inv
        inv.on_hand += qty
        _move(db, inv, "reception", qty, actor_id, reason=f"Réception {reference}"[:255])
    return len(lines)


def apply_adjustment(
    db: Session, store_id: int, product_id: int, delta: int, reason: str, actor_id: uuid.UUID
) -> Inventory:
    rows = lock_rows(db, store_id, [product_id])
    inv = rows.get(product_id)
    if inv is None:
        raise ApiError(404, "inventory_not_found", "Aucun stock pour ce produit dans ce magasin")
    if inv.on_hand + delta < inv.reserved:
        raise conflict("adjustment_below_reserved", "L'ajustement rendrait le stock inférieur aux réservations")
    inv.on_hand += delta
    _move(db, inv, "adjustment", delta, actor_id, reason=reason)
    return inv


def ledger_mismatches(db: Session) -> list[dict]:
    """Requête de vérification A-INV-01 : stock courant = somme des mouvements.

    Renvoie les lignes en désaccord (liste vide = grand livre cohérent).
    """
    types = ", ".join(f"'{t}'" for t in ON_HAND_TYPES)
    sql = text(
        f"""
        SELECT i.product_id, i.store_id, i.on_hand, COALESCE(m.total, 0) AS ledger
        FROM inventory i
        LEFT JOIN (
            SELECT product_id, store_id, SUM(quantity) AS total
            FROM stock_movements WHERE type IN ({types})
            GROUP BY product_id, store_id
        ) m ON m.product_id = i.product_id AND m.store_id = i.store_id
        WHERE i.on_hand <> COALESCE(m.total, 0)
        """
    )
    return [dict(r._mapping) for r in db.execute(sql)]


def reserved_mismatches(db: Session) -> list[dict]:
    """reserved = réservations - libérations - ventes issues de réservation."""
    sql = text(
        """
        SELECT i.product_id, i.store_id, i.reserved,
               COALESCE(SUM(CASE WHEN m.type='reservation' THEN m.quantity
                                 WHEN m.type='release' THEN -m.quantity
                                 WHEN m.type='sale' THEN m.quantity ELSE 0 END), 0) AS ledger
        FROM inventory i
        LEFT JOIN stock_movements m ON m.product_id = i.product_id AND m.store_id = i.store_id
        GROUP BY i.product_id, i.store_id, i.reserved
        HAVING i.reserved <> COALESCE(SUM(CASE WHEN m.type='reservation' THEN m.quantity
                                 WHEN m.type='release' THEN -m.quantity
                                 WHEN m.type='sale' THEN m.quantity ELSE 0 END), 0)
        """
    )
    return [dict(r._mapping) for r in db.execute(sql)]


def count_low_stock(db: Session, store_id: int) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(Inventory)
            .where(
                Inventory.store_id == store_id, (Inventory.on_hand - Inventory.reserved) <= Inventory.reorder_threshold
            )
        )
        or 0
    )
