"""Machine à états de la commande (A-ORD-07).

pending_payment → paid → preparing → ready_for_pickup → picked_up
          ↘ expired      ↘ cancelled → refunded
Toute transition absente de ALLOWED est refusée (409). Chaque transition est
horodatée avec son auteur dans order_status_history.
"""

import uuid

from sqlalchemy.orm import Session

from app.core.errors import conflict
from app.models import Order, OrderStatusHistory

ALLOWED: dict[str, set[str]] = {
    "pending_payment": {"paid", "expired", "cancelled"},
    "paid": {"preparing", "cancelled"},
    "preparing": {"ready_for_pickup", "cancelled"},
    "ready_for_pickup": {"picked_up", "cancelled"},
    "picked_up": {"refunded"},  # retour complet dans les 30 jours (A-INV-06)
    "cancelled": {"refunded"},
    "expired": {"paid"},  # paiement arrivé après l'expiration et stock encore disponible
    "refunded": set(),
}


def can_transition(current: str, target: str) -> bool:
    return target in ALLOWED.get(current, set())


def transition(db: Session, order: Order, target: str, actor_id: uuid.UUID | None, note: str | None = None) -> None:
    if not can_transition(order.status, target):
        raise conflict(
            "invalid_transition",
            f"Transition {order.status} → {target} interdite",
            {"from": order.status, "to": target},
        )
    order.history.append(OrderStatusHistory(from_status=order.status, to_status=target, actor_id=actor_id, note=note))
    order.status = target
