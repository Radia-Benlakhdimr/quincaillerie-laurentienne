"""Routes /auth (module 1)."""

from fastapi import APIRouter, Cookie, Depends, Header, Request, Response
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import CurrentUser, client_ip, current_user
from app.core.errors import ApiError
from app.core.ratelimit import limiter
from app.db import get_db
from app.models import User
from app.schemas.auth import (
    ForgotIn,
    LoginIn,
    MfaSetupOut,
    MfaVerifyIn,
    RefreshIn,
    RegisterIn,
    ResetIn,
    TokenOut,
    UserOut,
    VerifyEmailIn,
)
from app.schemas.common import Message
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])
COOKIE = "ql_refresh"
_s = get_settings()


def user_out(u: User) -> UserOut:
    return UserOut(
        id=u.id,
        email=u.email,
        role=u.role,
        first_name=u.first_name,
        last_name=u.last_name,
        language=u.language,
        email_verified=u.email_verified_at is not None,
        mfa_enabled=u.mfa_enabled,
        marketing_opt_in=u.marketing_opt_in,
        store_ids=u.store_ids,
    )


def _native(client_type: str | None) -> bool:
    return (client_type or "").lower() in ("mobile", "desktop")


def _set_cookie(response: Response, token: str) -> None:
    s = get_settings()
    response.set_cookie(
        COOKIE,
        token,
        max_age=s.refresh_token_days * 86400,
        httponly=True,
        secure=s.cookie_secure,
        samesite=s.cookie_samesite,
        path=f"{s.api_prefix}/auth",
    )


def _token_out(pair: auth_service.TokenPair, response: Response, client_type: str | None) -> TokenOut:
    _set_cookie(response, pair.refresh_token)
    return TokenOut(
        access_token=pair.access_token,
        expires_in=get_settings().access_token_minutes * 60,
        mfa_required=pair.mfa_required,
        mfa_setup_required=pair.mfa_setup_required,
        refresh_token=pair.refresh_token if _native(client_type) else None,
        user=user_out(pair.user),
    )


@router.post("/register", status_code=202, response_model=Message)
@limiter.limit(_s.rate_limit_register)
def register(request: Request, body: RegisterIn, db: Session = Depends(get_db)) -> Message:
    auth_service.register_client(
        db,
        body.email,
        body.password,
        body.first_name,
        body.last_name,
        body.language,
        body.accept_privacy,
        body.marketing_opt_in,
    )
    db.commit()
    # Réponse identique si le courriel existe déjà (aucune énumération).
    return Message(detail="Vérifiez votre boîte courriel pour activer votre compte.", code="check_email")


@router.post("/verify-email", response_model=Message)
def verify_email(body: VerifyEmailIn, db: Session = Depends(get_db)) -> Message:
    auth_service.verify_email(db, body.token)
    db.commit()
    return Message(detail="Courriel vérifié", code="email_verified")


@router.post("/resend-verification", status_code=202, response_model=Message)
@limiter.limit(_s.rate_limit_password)
def resend_verification(
    request: Request, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)
) -> Message:
    if cu.user.email_verified_at is None:
        auth_service.send_verification_email(db, cu.user)
        db.commit()
    return Message(detail="Courriel envoyé", code="check_email")


@router.post("/login", response_model=TokenOut)
@limiter.limit(_s.rate_limit_login)
def login(
    request: Request,
    response: Response,
    body: LoginIn,
    db: Session = Depends(get_db),
    x_client_type: str | None = Header(default=None),
) -> TokenOut:
    pair = auth_service.login(db, body.email, body.password, client_ip(request))
    db.commit()
    return _token_out(pair, response, x_client_type)


@router.post("/refresh", response_model=TokenOut)
@limiter.limit("30/minute")
def refresh(
    request: Request,
    response: Response,
    body: RefreshIn | None = None,
    ql_refresh: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
    x_client_type: str | None = Header(default=None),
) -> TokenOut:
    token = ql_refresh or (body.refresh_token if body else None)
    if not token:
        raise ApiError(401, "refresh_invalid", "Session expirée")
    pair = auth_service.refresh(db, token)
    db.commit()
    return _token_out(pair, response, x_client_type)


@router.post("/logout", response_model=Message)
def logout(
    response: Response,
    body: RefreshIn | None = None,
    ql_refresh: str | None = Cookie(default=None),
    db: Session = Depends(get_db),
) -> Message:
    auth_service.logout(db, ql_refresh or (body.refresh_token if body else None))
    db.commit()
    response.delete_cookie(COOKIE, path=f"{get_settings().api_prefix}/auth")
    return Message(detail="Déconnecté", code="logged_out")


@router.post("/password/forgot", status_code=202, response_model=Message)
@limiter.limit(_s.rate_limit_password)
def forgot(request: Request, body: ForgotIn, db: Session = Depends(get_db)) -> Message:
    auth_service.start_password_reset(db, body.email)
    db.commit()
    return Message(detail="Si un compte existe, un courriel a été envoyé.", code="check_email")


@router.post("/password/reset", response_model=Message)
@limiter.limit(_s.rate_limit_password)
def reset(request: Request, body: ResetIn, db: Session = Depends(get_db)) -> Message:
    auth_service.reset_password(db, body.token, body.new_password)
    db.commit()
    return Message(detail="Mot de passe modifié", code="password_changed")


@router.post("/mfa/setup", response_model=MfaSetupOut)
def mfa_setup(cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> MfaSetupOut:
    secret, uri = auth_service.mfa_setup(db, cu.user)
    db.commit()
    return MfaSetupOut(secret=secret, otpauth_uri=uri)


@router.post("/mfa/verify", response_model=TokenOut)
@limiter.limit("10/minute")
def mfa_verify(
    request: Request,
    response: Response,
    body: MfaVerifyIn,
    cu: CurrentUser = Depends(current_user),
    db: Session = Depends(get_db),
    x_client_type: str | None = Header(default=None),
) -> TokenOut:
    access, refresh_token = auth_service.mfa_verify(db, cu.user, body.code, client_ip(request))
    db.commit()
    pair = auth_service.TokenPair(access, refresh_token, False, False, cu.user)
    return _token_out(pair, response, x_client_type)
