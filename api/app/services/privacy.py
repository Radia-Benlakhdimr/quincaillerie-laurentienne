"""Loi 25 : droit d'accès / portabilité (A-PRV-02) et suppression (A-PRV-03).

Suppression = anonymisation : les renseignements personnels disparaissent, mais
les commandes restent (obligations comptables) avec une référence client anonyme.
"""

import uuid

from sqlalchemy import delete, select, update
from sqlalchemy.orm import Session

from app.core.security import hash_password, new_opaque_token, utcnow
from app.models import Cart, ChatSession, Consent, Order, Review, User
from app.services.audit import audit
from app.services.auth_service import revoke_all


def export_user(db: Session, user: User) -> dict:
    orders = db.scalars(select(Order).where(Order.user_id == user.id).order_by(Order.created_at)).all()
    consents = db.scalars(select(Consent).where(Consent.user_id == user.id).order_by(Consent.granted_at)).all()
    reviews = db.scalars(select(Review).where(Review.user_id == user.id)).all()
    return {
        "generated_at": utcnow().isoformat(),
        "profile": {
            "id": str(user.id),
            "email": user.email,
            "first_name": user.first_name,
            "last_name": user.last_name,
            "language": user.language,
            "marketing_opt_in": user.marketing_opt_in,
            "email_verified_at": user.email_verified_at.isoformat() if user.email_verified_at else None,
            "created_at": user.created_at.isoformat(),
        },
        "consents": [
            {
                "type": c.type,
                "version": c.version,
                "granted_at": c.granted_at.isoformat(),
                "revoked_at": c.revoked_at.isoformat() if c.revoked_at else None,
            }
            for c in consents
        ],
        "orders": [
            {
                "number": o.number,
                "status": o.status,
                "store_id": o.store_id,
                "total_cents": o.total_cents,
                "created_at": o.created_at.isoformat(),
                "items": [
                    {
                        "sku": i.sku_snapshot,
                        "name": i.product_name_snapshot,
                        "quantity": i.quantity,
                        "unit_price_cents": i.unit_price_cents,
                    }
                    for i in o.items
                ],
            }
            for o in orders
        ],
        "reviews": [{"product_id": r.product_id, "rating": r.rating, "comment": r.comment} for r in reviews],
    }


def anonymize_user(db: Session, user: User, ip: str | None) -> None:
    anon = f"deleted-{uuid.uuid4().hex[:12]}@anonymized.invalid"
    user.email = anon
    user.first_name = None
    user.last_name = None
    user.password_hash = hash_password(new_opaque_token())  # connexion impossible
    user.mfa_secret = None
    user.mfa_enabled = False
    user.marketing_opt_in = False
    user.is_active = False
    user.anonymized_at = utcnow()
    db.execute(update(Order).where(Order.user_id == user.id).values(customer_last_name=None))
    db.execute(
        update(Consent).where(Consent.user_id == user.id, Consent.revoked_at.is_(None)).values(revoked_at=utcnow())
    )
    db.execute(update(Review).where(Review.user_id == user.id).values(comment=""))
    db.execute(delete(Cart).where(Cart.user_id == user.id))
    db.execute(update(ChatSession).where(ChatSession.user_id == user.id).values(user_id=None))
    revoke_all(db, user.id)
    audit(db, user.id, "privacy.anonymized", "user", user.id, ip=ip)
