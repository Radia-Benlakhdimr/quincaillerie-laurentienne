"""Dépendances FastAPI : utilisateur courant, rôles, MFA, magasin.

ENF-04 : chaque route protégée déclare explicitement le rôle exigé ; la
propriété (client propriétaire, magasin du commis) est vérifiée dans les services.
"""

import uuid
from collections.abc import Callable

import jwt
from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.errors import ApiError, forbidden
from app.core.security import decode_access_token
from app.db import get_db
from app.models import User

bearer = HTTPBearer(auto_error=False)


class CurrentUser:
    def __init__(self, user: User, claims: dict):
        self.user = user
        self.claims = claims

    @property
    def id(self) -> uuid.UUID:
        return self.user.id

    @property
    def role(self) -> str:
        return self.user.role

    @property
    def mfa(self) -> bool:
        return bool(self.claims.get("mfa"))

    @property
    def store_ids(self) -> list[int]:
        return self.user.store_ids


def _load(db: Session, creds: HTTPAuthorizationCredentials | None) -> CurrentUser | None:
    if creds is None or creds.scheme.lower() != "bearer":
        return None
    try:
        claims = decode_access_token(creds.credentials)
    except jwt.ExpiredSignatureError as exc:
        raise ApiError(401, "token_expired", "Jeton expiré") from exc
    except jwt.InvalidTokenError as exc:
        raise ApiError(401, "token_invalid", "Jeton invalide") from exc
    user = db.get(User, uuid.UUID(claims["sub"]))
    if user is None or not user.is_active:
        raise ApiError(401, "token_invalid", "Compte inactif")
    # Un changement de rôle invalide immédiatement les anciens jetons.
    if claims.get("role") != user.role:
        raise ApiError(401, "token_invalid", "Rôle modifié")
    return CurrentUser(user, claims)


def optional_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> CurrentUser | None:
    return _load(db, creds)


def current_user(
    creds: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)
) -> CurrentUser:
    cu = _load(db, creds)
    if cu is None:
        raise ApiError(401, "not_authenticated", "Authentification requise")
    return cu


def require_roles(*roles: str, mfa: bool | None = None) -> Callable[..., CurrentUser]:
    """Exige un des rôles. Pour le personnel, la MFA complétée est exigée (A-AUTH-06)."""

    def dep(cu: CurrentUser = Depends(current_user)) -> CurrentUser:
        if cu.role not in roles:
            raise forbidden("role_forbidden")
        needs_mfa = mfa if mfa is not None else cu.user.is_staff
        if needs_mfa and not cu.mfa:
            raise ApiError(403, "mfa_required", "Authentification multifacteur requise")
        return cu

    return dep


client_only = require_roles("client")
staff_any = require_roles("clerk", "manager", "admin")
manager_up = require_roles("manager", "admin")
admin_only = require_roles("admin")


def check_store_access(cu: CurrentUser, store_id: int) -> None:
    """Commis et gérants : seulement leurs magasins (A-D4). Administrateur : tous."""
    if cu.role == "admin":
        return
    if store_id not in cu.store_ids:
        raise forbidden("store_forbidden", "Ce magasin ne fait pas partie de vos affectations")


def client_ip(request: Request) -> str | None:
    """Adresse IP valide seulement (colonne INET). Derrière un proxy, lancer uvicorn
    avec --proxy-headers pour que request.client reflète X-Forwarded-For."""
    import ipaddress

    host = request.client.host if request.client else None
    try:
        return str(ipaddress.ip_address(host)) if host else None
    except ValueError:
        return None
