"""Module 1 — A-AUTH-01 à 07."""

from datetime import timedelta

import pyotp
from sqlalchemy import select

from app.core.security import create_access_token, utcnow
from app.models import Consent, User
from app.services import email as email_svc
from tests.conftest import PASSWORD, auth, make_user

API = "/api/v1"


def _register(client, email="nouveau@exemple.test", password="Un-Mot-De-Passe-Solide-2026", **kw):
    body = {
        "email": email,
        "password": password,
        "first_name": "Julie",
        "last_name": "Roy",
        "language": "fr",
        "accept_privacy": True,
    } | kw
    return client.post(f"{API}/auth/register", json=body)


def _token_from_outbox(kind):
    mail = next(m for m in reversed(email_svc.OUTBOX) if m.kind == kind)
    return mail.body.split("token=")[1].split()[0]


def test_register_records_consent_and_requires_verification(client, db, world):
    r = _register(client)
    assert r.status_code == 202
    u = db.scalar(select(User).where(User.email == "nouveau@exemple.test"))
    assert u.email_verified_at is None
    consent = db.scalar(select(Consent).where(Consent.user_id == u.id))
    assert consent.type == "privacy" and consent.granted_at is not None and consent.version
    # A-AUTH-01 : compte non vérifié → aucune commande
    login = client.post(
        f"{API}/auth/login", json={"email": "nouveau@exemple.test", "password": "Un-Mot-De-Passe-Solide-2026"}
    )
    h = {"Authorization": f"Bearer {login.json()['access_token']}"}
    client.put(f"{API}/cart", json={"store_id": world["s1"].id}, headers=h)
    client.post(f"{API}/cart/items", json={"product_id": world["products"][0].id, "quantity": 1}, headers=h)
    assert client.post(f"{API}/checkout", json={}, headers=h).json()["code"] == "email_not_verified"
    # Vérification par le lien du courriel
    assert client.post(f"{API}/auth/verify-email", json={"token": _token_from_outbox("verify")}).status_code == 200
    db.refresh(u)
    assert u.email_verified_at is not None


def test_register_requires_consent(client):
    assert _register(client, accept_privacy=False).json()["code"] == "consent_required"


def test_weak_passwords_refused(client):
    for pw in ("court", "password1234", "motdepasse123", "aaaaaaaaaaaaaaa"):
        r = _register(client, email=f"x{len(pw)}@exemple.test", password=pw)
        assert r.status_code == 400 and r.json()["code"] == "weak_password", pw


def test_no_plaintext_password_stored(client, db):
    _register(client)
    u = db.scalar(select(User).where(User.email == "nouveau@exemple.test"))
    assert u.password_hash.startswith("$argon2id$")
    assert "Un-Mot-De-Passe-Solide-2026" not in u.password_hash


def test_duplicate_registration_does_not_enumerate(client, db):
    make_user(db, email="existe@exemple.test")
    a = _register(client, email="existe@exemple.test")
    b = _register(client, email="nexistepas@exemple.test")
    assert a.status_code == b.status_code == 202 and a.json() == b.json()


def test_login_refresh_logout_cycle(client, db):
    make_user(db, email="c@exemple.test")
    r = client.post(f"{API}/auth/login", json={"email": "C@Exemple.test", "password": PASSWORD})  # citext
    assert r.status_code == 200
    assert "ql_refresh" in r.cookies
    set_cookie = r.headers["set-cookie"].lower()
    assert "httponly" in set_cookie and "samesite=strict" in set_cookie
    assert r.json()["refresh_token"] is None  # le web ne reçoit jamais le jeton dans le corps
    old_cookie = r.cookies["ql_refresh"]
    r2 = client.post(f"{API}/auth/refresh")
    assert r2.status_code == 200
    # rotation : l'ancien jeton réutilisé → refus + révocation de la famille
    client.cookies.clear()
    reuse = client.post(f"{API}/auth/refresh", json={"refresh_token": old_cookie})
    assert reuse.json()["code"] == "refresh_reused"
    new_cookie = r2.cookies["ql_refresh"]
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": new_cookie}).status_code == 401


def test_logout_revokes_refresh(client, db):
    make_user(db, email="c@exemple.test")
    r = client.post(
        f"{API}/auth/login", json={"email": "c@exemple.test", "password": PASSWORD}, headers={"X-Client-Type": "mobile"}
    )
    rt = r.json()["refresh_token"]
    assert rt  # clients natifs : jeton dans le corps (SecureStore)
    client.post(f"{API}/auth/logout", json={"refresh_token": rt})
    client.cookies.clear()
    assert client.post(f"{API}/auth/refresh", json={"refresh_token": rt}).status_code == 401


def test_expired_access_token_401(client, db, monkeypatch):
    u = make_user(db)
    from app.core import security

    monkeypatch.setattr(security, "utcnow", lambda: utcnow() - timedelta(minutes=30))
    token = create_access_token(u.id, u.role, False, [])
    monkeypatch.undo()
    r = client.get(f"{API}/me", headers={"Authorization": f"Bearer {token}"})
    assert r.status_code == 401 and r.json()["code"] == "token_expired"


def test_tampered_token_rejected(client, db):
    u = make_user(db)
    token = auth(u)["Authorization"][:-3] + "abc"
    assert client.get(f"{API}/me", headers={"Authorization": token}).status_code == 401


def test_lockout_after_5_failures(client, db):
    """A-AUTH-07 : 5 échecs → blocage de 15 min, même avec le bon mot de passe."""
    make_user(db, email="cible@exemple.test")
    for _ in range(5):
        assert (
            client.post(
                f"{API}/auth/login", json={"email": "cible@exemple.test", "password": "mauvais-mot-de-passe"}
            ).status_code
            == 401
        )
    r = client.post(f"{API}/auth/login", json={"email": "cible@exemple.test", "password": PASSWORD})
    assert r.status_code == 429 and r.json()["code"] == "account_locked"
    assert r.json()["retry_after_seconds"] > 800


def test_rate_limit_on_login(client, db):
    from app.core.ratelimit import limiter

    limiter.enabled = True
    limiter.reset()
    try:
        codes = [
            client.post(f"{API}/auth/login", json={"email": "x@exemple.test", "password": "y"}).status_code
            for _ in range(12)
        ]
    finally:
        limiter.enabled = False
    assert 429 in codes


def test_password_reset_single_use_and_no_enumeration(client, db):
    make_user(db, email="reset@exemple.test")
    a = client.post(f"{API}/auth/password/forgot", json={"email": "reset@exemple.test"})
    b = client.post(f"{API}/auth/password/forgot", json={"email": "inconnu@exemple.test"})
    assert a.status_code == b.status_code == 202 and a.json() == b.json()
    token = _token_from_outbox("reset")
    ok = client.post(f"{API}/auth/password/reset", json={"token": token, "new_password": "Nouveau-Secret-Solide-99"})
    assert ok.status_code == 200
    again = client.post(f"{API}/auth/password/reset", json={"token": token, "new_password": "Autre-Secret-Solide-77"})
    assert again.json()["code"] == "token_invalid"
    assert (
        client.post(
            f"{API}/auth/login", json={"email": "reset@exemple.test", "password": "Nouveau-Secret-Solide-99"}
        ).status_code
        == 200
    )


def test_reset_token_expires(client, db, monkeypatch):
    make_user(db, email="reset@exemple.test")
    client.post(f"{API}/auth/password/forgot", json={"email": "reset@exemple.test"})
    token = _token_from_outbox("reset")
    from app.services import auth_service

    monkeypatch.setattr(auth_service, "utcnow", lambda: utcnow() + timedelta(minutes=31))
    assert (
        client.post(
            f"{API}/auth/password/reset", json={"token": token, "new_password": "Nouveau-Secret-Solide-99"}
        ).status_code
        == 400
    )


def test_staff_mfa_flow(client, db, world):
    """A-AUTH-06 : le personnel n'accède à rien sans MFA complétée."""
    u = make_user(db, "clerk", [world["s1"]], email="commis@exemple.test", mfa_enabled=False)
    r = client.post(f"{API}/auth/login", json={"email": "commis@exemple.test", "password": PASSWORD})
    body = r.json()
    assert body["mfa_required"] and body["mfa_setup_required"]
    h = {"Authorization": f"Bearer {body['access_token']}"}
    blocked = client.get(f"{API}/staff/dashboard", params={"store_id": world["s1"].id}, headers=h)
    assert blocked.status_code == 403 and blocked.json()["code"] == "mfa_required"
    setup = client.post(f"{API}/auth/mfa/setup", headers=h).json()
    assert setup["otpauth_uri"].startswith("otpauth://totp/")
    assert client.post(f"{API}/auth/mfa/verify", json={"code": "000000"}, headers=h).status_code == 401
    code = pyotp.TOTP(setup["secret"]).now()
    verified = client.post(f"{API}/auth/mfa/verify", json={"code": code}, headers=h)
    assert verified.status_code == 200
    h2 = {"Authorization": f"Bearer {verified.json()['access_token']}"}
    assert client.get(f"{API}/staff/dashboard", params={"store_id": world["s1"].id}, headers=h2).status_code == 200
    db.refresh(u)
    assert u.mfa_enabled and u.mfa_secret and setup["secret"] not in u.mfa_secret  # secret chiffré


def test_role_change_invalidates_token(client, db, world):
    u = make_user(db, "manager", [world["s1"]])
    h = auth(u)
    u.role = "clerk"
    db.commit()
    assert client.get(f"{API}/me", headers=h).status_code == 401
