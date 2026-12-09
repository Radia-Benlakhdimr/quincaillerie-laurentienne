"""Ingestion de la base de connaissances dans PostgreSQL (table document_chunks).

    cd api && python ../rag/ingest.py            # ingère seulement ce qui a changé
    cd api && python ../rag/ingest.py --force    # recalcule tout

Idempotent : chaque document a une empreinte SHA-256 (métadonnées + contenu) ;
un document inchangé n'est pas ré-encodé. Les documents retirés du dossier
sont supprimés de l'index. Seuls les fichiers `approved: true` sont ingérés.

Règle du cahier : AUCUN renseignement personnel ni avis de client dans /rag/sources.
"""

import argparse
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent / "api"))

from app.db import SessionLocal  # noqa: E402
from app.services.rag import ingest_directory  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dir", default=str(ROOT / "sources"))
    args = ap.parse_args()
    t0 = time.perf_counter()
    db = SessionLocal()
    try:
        stats = ingest_directory(db, Path(args.dir), force=args.force)
    finally:
        db.close()
    print(f"Ingestion terminée en {time.perf_counter() - t0:.1f} s : {stats}")


if __name__ == "__main__":
    main()
