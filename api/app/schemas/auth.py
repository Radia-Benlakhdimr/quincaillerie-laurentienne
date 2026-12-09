import uuid
from typing import Literal

import email_validator
from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORM

# Les comptes de démonstration utilisent le domaine réservé « .test » (RFC 6761) pour
# qu'aucun courriel ne parte jamais vers une vraie adresse. On l'autorise explicitement.
if "test" in email_validator.SPECIAL_USE_DOMAIN_NAMES:
    email_validator.SPECIAL_USE_DOMAIN_NAMES.remove("test")


class RegisterIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    language: Literal["fr", "en"] = "fr"
    accept_privacy: bool
    marketing_opt_in: bool = False


class LoginIn(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class UserOut(ORM):
    id: uuid.UUID
    email: str
    role: str
    first_name: str | None
    last_name: str | None
    language: str
    email_verified: bool
    mfa_enabled: bool
    marketing_opt_in: bool
    store_ids: list[int]


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int
    mfa_required: bool = False
    mfa_setup_required: bool = False
    # Rempli seulement pour les clients natifs (en-tête X-Client-Type: mobile|desktop) :
    # le web utilise exclusivement le témoin httpOnly. Voir ADR-0004.
    refresh_token: str | None = None
    user: UserOut


class RefreshIn(BaseModel):
    refresh_token: str | None = None


class ForgotIn(BaseModel):
    email: EmailStr


class ResetIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)
    new_password: str = Field(min_length=1, max_length=128)


class VerifyEmailIn(BaseModel):
    token: str = Field(min_length=10, max_length=200)


class MfaSetupOut(BaseModel):
    secret: str
    otpauth_uri: str


class MfaVerifyIn(BaseModel):
    code: str = Field(min_length=6, max_length=8, pattern=r"^\d{6,8}$")
