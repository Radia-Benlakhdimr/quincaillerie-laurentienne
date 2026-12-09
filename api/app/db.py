"""Connexion à PostgreSQL (SQLAlchemy 2.x, mode synchrone + psycopg 3).

Choix du mode synchrone : FastAPI exécute les routes `def` dans un pool de fils ;
chaque requête a sa propre transaction. C'est plus simple à expliquer et à tester
(verrous `SELECT ... FOR UPDATE`) qu'un mélange async/sync. Voir ADR-0002.
"""

from collections.abc import Iterator

from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings


class Base(DeclarativeBase):
    pass


_settings = get_settings()
engine = create_engine(_settings.database_url, pool_pre_ping=True, pool_size=10, max_overflow=40)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


_HAS_PGVECTOR: bool | None = None


def has_pgvector(db: Session) -> bool:
    """Vrai si l'extension pgvector est installée dans la base courante.

    En production (Neon, Render, image CI pgvector/pgvector) elle l'est toujours.
    Le repli (tableau float8[] + calcul en Python) existe seulement pour qu'un
    poste de développement sans pgvector puisse quand même lancer l'API (ENF-14).
    """
    global _HAS_PGVECTOR
    if _HAS_PGVECTOR is None:
        _HAS_PGVECTOR = bool(db.execute(text("SELECT 1 FROM pg_extension WHERE extname = 'vector'")).scalar())
    return _HAS_PGVECTOR
