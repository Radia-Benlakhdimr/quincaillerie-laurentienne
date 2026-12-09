"""Logique d'authentification (module 1, A-AUTH-01 à 07)."""

import uuid
from dataclasses import dataclass
from datetime import timedelta

import pyotp
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.errors import ApiError, bad_request
from app.core.security import (
    DUMMY_HASH,
    create_access_token,
    decrypt_secret,
    encrypt_secret,
    hash_password,
    new_opaque_token,
    password_problems,
    sha256,
    utcnow,
    verify_password,
)
from app.models import (
    Consent,
    EmailVerificationToken,
    PasswordResetToken,
    RefreshToken,
    User,
)
from app.services.audit import audit
from app.services.email import send_email

PRIVACY_POLICY_VERSION = "2026-10"


@dataclass
class TokenPair:
    access_token: str
    refresh_token: str
    mfa_required: bool
    mfa_setup_required: bool
    user: User


def register_client(
    db: Session,
    email: str,
    password: str,
    first_name: str,
    last_name: str,
    language: str,
    accept_privacy: bool,
    marketing_opt_in: bool,
) -> User:
    if not accept_privacy:
        raise bad_request("consent_required", "Le consentement à la politique de confidentialité est requis")
    problems = password_problems(password, email)
    if problems:
        raise bad_request("weak_password", "Mot de passe trop faible", {"problems": problems})
    existing = db.scalar(select(User).where(User.email == email))
    if existing is not None:
        # Pas d'énumération : même réponse qu'une inscription réussie ; on avertit
        # plutôt le vrai propriétaire par courriel (ici : un lien de réinitialisation).
        start_password_reset(db, email)
        return existing
    user = User(
        email=email.strip(),
        password_hash=hash_password(password),
        role="client",
        first_name=first_name.strip(),
        last_name=last_name.strip(),
        language=language,
        marketing_opt_in=marketing_opt_in,
    )
    db.add(user)
    db.flush()
    db.add(Consent(user_id=user.id, type="privacy", version=PRIVACY_POLICY_VERSION))
    if marketing_opt_in:
        db.add(Consent(user_id=user.id, type="marketing", version=PRIVACY_POLICY_VERSION))
    send_verification_email(db, user)
    audit(db, user.id, "user.register", "user", user.id)
    return user


def send_verification_email(db: Session, user: User) -> str:
    s = get_settings()
    token = new_opaque_token()
    db.add(
        EmailVerificationToken(
            user_id=user.id,
            token_hash=sha256(token),
            expires_at=utcnow() + timedelta(hours=s.email_verify_hours),
        )
    )
    send_email(user.email, "verify", user.language, link=f"{s.public_web_url}/verify-email?token={token}")
    return token


def verify_email(db: Session, token: str) -> None:
    row = db.scalar(
        select(EmailVerificationToken).where(EmailVerificationToken.token_hash == sha256(token)).with_for_update()
    )
    if row is None or row.used_at is not None or row.expires_at < utcnow():
        raise bad_request("token_invalid", "Lien invalide ou expiré")
    row.used_at = utcnow()
    user = db.get(User, row.user_id)
    if user and user.email_verified_at is None:
        user.email_verified_at = utcnow()


def _issue(db: Session, user: User, mfa: bool) -> tuple[str, str]:
    s = get_settings()
    refresh = new_opaque_token()
    db.add(
        RefreshToken(
            user_id=user.id,
            token_hash=sha256(refresh),
            mfa=mfa,
            expires_at=utcnow() + timedelta(days=s.refresh_token_days),
        )
    )
    access = create_access_token(user.id, user.role, mfa, user.store_ids)
    return access, refresh


def login(db: Session, email: str, password: str, ip: str | None) -> TokenPair:
    s = get_settings()
    user = db.scalar(select(User).where(User.email == email).with_for_update())
    if user is None or not user.is_active:
        verify_password(password, DUMMY_HASH)  # même temps de calcul
        raise ApiError(401, "invalid_credentials", "Courriel ou mot de passe invalide")
    now = utcnow()
    if user.locked_until and user.locked_until > now:
        raise ApiError(
            429,
            "account_locked",
            "Trop d'échecs. Réessayez plus tard.",
            {"retry_after_seconds": int((user.locked_until - now).total_seconds())},
        )
    if not verify_password(password, user.password_hash):
        user.failed_login_count += 1
        if user.failed_login_count >= s.max_failed_logins:
            user.locked_until = now + timedelta(minutes=s.lockout_minutes)
            user.failed_login_count = 0
            audit(db, user.id, "user.locked", "user", user.id, ip=ip)
        db.commit()
        raise ApiError(401, "invalid_credentials", "Courriel ou mot de passe invalide")
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    access, refresh = _issue(db, user, mfa=False)
    audit(db, user.id, "user.login", "user", user.id, ip=ip)
    return TokenPair(
        access_token=access,
        refresh_token=refresh,
        mfa_required=user.is_staff,
        mfa_setup_required=user.is_staff and not user.mfa_enabled,
        user=user,
    )


def refresh(db: Session, token: str) -> TokenPair:
    """Rotation : l'ancien jeton est révoqué et un nouveau est émis.

    Réutilisation d'un jeton déjà révoqué = vol probable : on révoque toute la famille.
    """
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256(token)).with_for_update())
    if row is None:
        raise ApiError(401, "refresh_invalid", "Session expirée")
    if row.revoked_at is not None:
        db.execute(
            update(RefreshToken)
            .where(RefreshToken.user_id == row.user_id, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=utcnow())
        )
        db.commit()
        raise ApiError(401, "refresh_reused", "Session révoquée")
    if row.expires_at < utcnow():
        raise ApiError(401, "refresh_invalid", "Session expirée")
    user = db.get(User, row.user_id)
    if user is None or not user.is_active:
        raise ApiError(401, "refresh_invalid", "Session expirée")
    row.revoked_at = utcnow()
    access, new_refresh = _issue(db, user, mfa=row.mfa)
    return TokenPair(access, new_refresh, user.is_staff and not row.mfa, user.is_staff and not user.mfa_enabled, user)


def logout(db: Session, token: str | None) -> None:
    if not token:
        return
    row = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256(token)))
    if row and row.revoked_at is None:
        row.revoked_at = utcnow()


def revoke_all(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.user_id == user_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def start_password_reset(db: Session, email: str) -> None:
    """Toujours la même réponse côté route, que le courriel existe ou non (A-AUTH-04)."""
    s = get_settings()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not user.is_active:
        return
    token = new_opaque_token()
    db.add(
        PasswordResetToken(
            user_id=user.id,
            token_hash=sha256(token),
            expires_at=utcnow() + timedelta(minutes=s.password_reset_minutes),
        )
    )
    send_email(user.email, "reset", user.language, link=f"{s.public_web_url}/reset-password?token={token}")


def reset_password(db: Session, token: str, new_password: str) -> None:
    row = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == sha256(token)).with_for_update())
    if row is None or row.used_at is not None or row.expires_at < utcnow():
        raise bad_request("token_invalid", "Lien invalide ou expiré")
    user = db.get(User, row.user_id)
    problems = password_problems(new_password, user.email if user else None)
    if problems:
        raise bad_request("weak_password", "Mot de passe trop faible", {"problems": problems})
    row.used_at = utcnow()
    user.password_hash = hash_password(new_password)
    user.failed_login_count = 0
    user.locked_until = None
    revoke_all(db, user.id)  # déconnecte toutes les sessions
    audit(db, user.id, "user.password_reset", "user", user.id)


# ---------- MFA TOTP (A-AUTH-06) ----------
def mfa_setup(db: Session, user: User) -> tuple[str, str]:
    if user.mfa_enabled:
        raise bad_request("mfa_already_enabled", "La MFA est déjà activée")
    secret = pyotp.random_base32()
    user.mfa_secret = encrypt_secret(secret)
    uri = pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name="Quincaillerie Laurentienne")
    return secret, uri


def mfa_verify(db: Session, user: User, code: str, ip: str | None) -> tuple[str, str]:
    if not user.mfa_secret:
        raise bad_request("mfa_not_setup", "Configurez d'abord la MFA")
    secret = decrypt_secret(user.mfa_secret)
    if not secret or not pyotp.TOTP(secret).verify(code.strip(), valid_window=1):
        audit(db, user.id, "user.mfa_failed", "user", user.id, ip=ip)
        db.commit()
        raise ApiError(401, "mfa_invalid", "Code invalide")
    if not user.mfa_enabled:
        user.mfa_enabled = True
        audit(db, user.id, "user.mfa_enabled", "user", user.id, ip=ip)
    return _issue(db, user, mfa=True)
