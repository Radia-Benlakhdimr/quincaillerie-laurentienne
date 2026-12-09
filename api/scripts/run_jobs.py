"""Exécute une fois les tâches planifiées (cron de l'hébergeur, plusieurs instances)."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.tasks.jobs import run_once  # noqa: E402

if __name__ == "__main__":
    print(run_once())
