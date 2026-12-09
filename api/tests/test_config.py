"""A05 : la production refuse les secrets de développement."""

import pytest
from cryptography.fernet import Fernet
from pydantic import ValidationError

from app.core.config import Settings


def test_production_refuses_dev_defaults():
    with pytest.raises(ValidationError) as exc:
        Settings(_env_file=None, environment="production")
    msg = str(exc.value)
    for name in ("jwt_secret", "pickup_secret", "fernet_key", "stripe_secret_key"):
        assert name in msg


def test_production_accepts_real_secrets():
    s = Settings(
        _env_file=None,
        environment="production",
        jwt_secret="j" * 48,
        pickup_secret="p" * 48,
        fernet_key=Fernet.generate_key().decode(),
        stripe_secret_key="sk_test_exemple",
        stripe_webhook_secret="whsec_exemple_prod",
        cookie_secure=True,
    )
    assert s.is_production


def test_development_keeps_defaults():
    assert Settings(_env_file=None, environment="development").jwt_secret
