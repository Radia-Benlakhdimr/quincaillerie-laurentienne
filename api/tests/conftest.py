"""Fixtures pytest. Base de test PostgreSQL réelle (verrous, contraintes, plein texte).

Variables : TEST_DATABASE_URL (sinon postgres local). La CI fournit un conteneur
pgvector/pgvector:pg16 (voir .github/workflows/api-ci.yml).
"""

import os
import uuid

TEST_DB = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://postgres:postgres@localhost:5432/ql_test")
os.environ["DATABASE_URL"] = TEST_DB
os.environ["ENVIRONMENT"] = "test"
os.environ["BACKGROUND_JOBS_ENABLED"] = "false"
os.environ["RATE_LIMIT_ENABLED"] = "false"
os.environ["COOKIE_SECURE"] = "false"
os.environ["STRIPE_SECRET_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["STRIPE_WEBHOOK_SECRET"] = "whsec_test_secret"

import pytest  # noqa: E402
from alembic.config import Config  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402

from alembic import command  # noqa: E402
from app.core.security import create_access_token, hash_password, utcnow  # noqa: E402
from app.db import SessionLocal  # noqa: E402
from app.models import (  # noqa: E402
    Category,
    Inventory,
    Product,
    StaffAssignment,
    StockMovement,
    Store,
    User,
)
from app.services import email as email_svc  # noqa: E402

PASSWORD = "Correct-Horse-Battery-42"
_HASH = hash_password(PASSWORD)


def _ensure_database() -> None:
    from sqlalchemy.engine import make_url

    url = make_url(TEST_DB)
    admin = create_engine(url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    with admin.connect() as c:
        if not c.execute(text("SELECT 1 FROM pg_database WHERE datname=:d"), {"d": url.database}).scalar():
            c.execute(text(f'CREATE DATABASE "{url.database}"'))
    admin.dispose()


@pytest.fixture(scope="session", autouse=True)
def migrated():
    _ensure_database()
    cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    cfg.set_main_option("script_location", os.path.join(os.path.dirname(__file__), "..", "alembic"))
    command.downgrade(cfg, "base")
    command.upgrade(cfg, "head")
    yield


TABLES = (
    "chat_feedback, chat_messages, chat_sessions, document_chunks, kb_documents, audit_logs, order_status_history, "
    "order_items, stock_movements, orders, payment_events, promo_codes, promotions, cart_items, carts, "
    "adjustment_requests, inventory, product_images, reviews, products, categories, staff_assignments, consents, "
    "refresh_tokens, password_reset_tokens, email_verification_tokens, users, stores"
)


@pytest.fixture(autouse=True)
def clean():
    db = SessionLocal()
    db.execute(text(f"TRUNCATE {TABLES} RESTART IDENTITY CASCADE"))
    db.commit()
    db.close()
    email_svc.OUTBOX.clear()
    yield


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.close()


@pytest.fixture
def client():
    from app.main import app

    with TestClient(app) as c:
        yield c


@pytest.fixture
def world(db):
    """Deux magasins, une catégorie, quelques produits avec stock cohérent."""
    s1 = Store(code="SJ", name="Saint-Jérôme", address="1 rue A", phone="450 555-0101", opening_hours={})
    s2 = Store(code="MT", name="Mont-Tremblant", address="2 rue B", phone="819 555-0103", opening_hours={})
    db.add_all([s1, s2])
    db.flush()
    cat = Category(slug="perceuses", name_fr="Perceuses", name_en="Drills")
    db.add(cat)
    db.flush()
    specs = [
        ("PER-1", "Perceuse-visseuse sans fil 20 V DeWalt", "DeWalt 20V cordless drill", "DeWalt", 19999),
        ("MES-1", "Équerre de charpentier 24 po", "Framing square 24 in", "Stanley", 1899),
        ("VIS-1", "Vis à bois Robertson (100)", "Robertson wood screws (100)", "Paulin", 899),
        ("ANC-1", "Boulons à ailettes 1/4 po", "1/4 in toggle bolts", "Toggler", 1199),
    ]
    products = []
    for sku, fr, en, brand, price in specs:
        p = Product(sku=sku, name_fr=fr, name_en=en, brand=brand, category_id=cat.id, price_cents=price, specs={})
        db.add(p)
        db.flush()
        products.append(p)
        for s, qty in ((s1, 50), (s2, 10)):
            db.add(Inventory(product_id=p.id, store_id=s.id, on_hand=qty, reserved=0, reorder_threshold=5))
            db.add(StockMovement(product_id=p.id, store_id=s.id, type="reception", quantity=qty, reason="init"))
    db.commit()
    return {"s1": s1, "s2": s2, "cat": cat, "products": products}


def make_user(db, role="client", stores=(), email=None, verified=True, mfa_enabled=None, last_name="Tremblay") -> User:
    u = User(
        email=email or f"{role}-{uuid.uuid4().hex[:8]}@exemple.test",
        password_hash=_HASH,
        role=role,
        first_name="Test",
        last_name=last_name,
        language="fr",
        email_verified_at=utcnow() if verified else None,
        mfa_enabled=bool(mfa_enabled if mfa_enabled is not None else role != "client"),
    )
    db.add(u)
    db.flush()
    for s in stores:
        db.add(StaffAssignment(user_id=u.id, store_id=s.id))
    db.commit()
    db.refresh(u)
    return u


def auth(user: User, mfa: bool | None = None) -> dict:
    mfa = user.role != "client" if mfa is None else mfa
    return {"Authorization": f"Bearer {create_access_token(user.id, user.role, mfa, user.store_ids)}"}


@pytest.fixture
def mk(db):
    def _mk(role="client", stores=(), **kw):
        u = make_user(db, role, stores, **kw)
        return u, auth(u)

    return _mk
