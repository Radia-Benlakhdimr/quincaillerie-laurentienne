"""Primitives de sécurité : hachage Argon2id, JWT, jetons opaques, chiffrement Fernet.

Points d'entrevue :
- Argon2id (ENF-02) : résistant aux GPU, paramètres par défaut d'argon2-cffi (RFC 9106).
- Jeton d'accès JWT court (15 min) ; jeton de rafraîchissement OPAQUE, stocké haché,
  envoyé dans un témoin httpOnly + Secure + SameSite=Strict (A-AUTH-02, ADR-0004).
- On compare toujours les empreintes en temps constant (hmac.compare_digest).
"""

import base64
import hashlib
import hmac
import secrets
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError
from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

_ph = PasswordHasher()  # Argon2id
_COMMON = {
    line.strip().lower()
    for line in (Path(__file__).parent / "common_passwords.txt").read_text(encoding="utf-8").splitlines()
    if line.strip()
}


def utcnow() -> datetime:
    return datetime.now(UTC)


# ---------- Mots de passe ----------
def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


# Empreinte factice : on vérifie quand même un mot de passe quand le courriel
# n'existe pas, pour que le temps de réponse ne révèle pas les comptes (énumération).
DUMMY_HASH = _ph.hash("dummy-password-for-timing-only")


def password_problems(password: str, email: str | None = None) -> list[str]:
    """Politique A-AUTH-03 : ≥ 12 caractères et absent de la liste des mots de passe courants."""
    problems: list[str] = []
    if len(password) < 12:
        problems.append("password_too_short")
    lowered = password.lower()
    if lowered in _COMMON or any(lowered == c * 2 for c in _COMMON if len(c) >= 6):
        problems.append("password_too_common")
    if email and email.split("@")[0].lower() in lowered and len(email.split("@")[0]) >= 4:
        problems.append("password_contains_email")
    if len(set(password)) < 5:
        problems.append("password_too_repetitive")
    return problems


# ---------- Jetons opaques (rafraîchissement, réinitialisation, vérification) ----------
def new_opaque_token() -> str:
    return secrets.token_urlsafe(32)


def sha256(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


# ---------- JWT d'accès ----------
def create_access_token(user_id: uuid.UUID, role: str, mfa: bool, store_ids: list[int]) -> str:
    s = get_settings()
    now = utcnow()
    payload = {
        "sub": str(user_id),
        "role": role,
        "mfa": mfa,
        "stores": store_ids,
        "type": "access",
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=s.access_token_minutes)).timestamp()),
        "jti": uuid.uuid4().hex,
    }
    return jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    s = get_settings()
    payload = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm], options={"require": ["exp", "sub", "type"]})
    if payload.get("type") != "access":
        raise jwt.InvalidTokenError("wrong token type")
    return payload


# ---------- Chiffrement des secrets MFA (A02) ----------
def _fernet() -> Fernet:
    return Fernet(get_settings().fernet_key.encode())


def encrypt_secret(value: str) -> str:
    return _fernet().encrypt(value.encode()).decode()


def decrypt_secret(value: str) -> str | None:
    try:
        return _fernet().decrypt(value.encode()).decode()
    except InvalidToken:
        return None


# ---------- Signature HMAC générique (jeton de cueillette) ----------
def b64url(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode()


def b64url_decode(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def hmac_sign(message: bytes, secret: str) -> str:
    return b64url(hmac.new(secret.encode(), message, hashlib.sha256).digest())


def constant_time_equals(a: str, b: str) -> bool:
    return hmac.compare_digest(a.encode(), b.encode())
