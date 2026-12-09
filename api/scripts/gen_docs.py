"""Génère la documentation dérivée du code (à relancer à chaque version) :
- docs/api/openapi.json        : contrat OpenAPI exporté de FastAPI
- docs/api/routes.md           : tableau des routes (méthode, chemin, accès)
- docs/03-dictionnaire-donnees.md : dictionnaire de données depuis les modèles SQLAlchemy

    cd api && python -m scripts.gen_docs
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("BACKGROUND_JOBS_ENABLED", "false")

from app import models  # noqa: E402,F401
from app.db import Base  # noqa: E402
from app.main import app  # noqa: E402

DOCS = Path(__file__).resolve().parents[2] / "docs"


def openapi() -> dict:
    spec = app.openapi()
    (DOCS / "api" / "openapi.json").write_text(json.dumps(spec, indent=2, ensure_ascii=False), encoding="utf-8")
    return spec


def routes(spec: dict) -> None:
    def access(op: dict, path: str) -> str:
        if path.startswith("/api/v1/admin"):
            return "Administrateur (+MFA)"
        if path.startswith("/api/v1/staff"):
            return "Personnel (+MFA, magasin affecté)"
        if path.startswith("/api/v1/webhooks"):
            return "Stripe (signature)"
        if any(path.startswith(f"/api/v1/{p}") for p in ("cart", "checkout", "orders")):
            return "Client (propriétaire)"
        if path.startswith("/api/v1/me"):
            return "Authentifié"
        return "Public"

    lines = ["# Routes de l'API (générées)", "", "| Méthode | Chemin | Résumé | Accès |", "|---|---|---|---|"]
    for path, ops in sorted(spec["paths"].items()):
        for method, op in ops.items():
            lines.append(f"| {method.upper()} | `{path}` | {op.get('summary', '')} | {access(op, path)} |")
    (DOCS / "api" / "routes.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def dictionary() -> None:
    out = ["# Dictionnaire de données (généré depuis les modèles SQLAlchemy)", "",
           "Montants en cents (entiers). Horodatages `timestamptz` (UTC). "
           "La table `document_chunks` (vecteurs pgvector) est créée par la migration 0001.", ""]
    for table in sorted(Base.metadata.sorted_tables, key=lambda t: t.name):
        out += [f"## `{table.name}`", "", "| Colonne | Type | Null | Clé / contrainte |", "|---|---|---|---|"]
        for col in table.columns:
            keys = []
            if col.primary_key:
                keys.append("PK")
            for fk in col.foreign_keys:
                keys.append(f"FK → {fk.target_fullname}")
            if col.unique:
                keys.append("UNIQUE")
            if col.computed is not None:
                keys.append("colonne générée")
            out.append(f"| {col.name} | {col.type} | {'oui' if col.nullable else 'non'} | {', '.join(keys)} |")
        checks = [c for c in table.constraints if c.__class__.__name__ == "CheckConstraint"]
        for c in checks:
            out.append(f"\n- CHECK `{c.name}` : `{c.sqltext}`")
        out.append("")
    (DOCS / "03-dictionnaire-donnees.md").write_text("\n".join(out), encoding="utf-8")


if __name__ == "__main__":
    spec = openapi()
    routes(spec)
    dictionary()
    print(f"OK : {len(spec['paths'])} chemins, {len(Base.metadata.tables)} tables")
