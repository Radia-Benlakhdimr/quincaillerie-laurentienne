"""Journaux structurés JSON avec identifiant de requête (ENF-13).

Un filtre masque les courriels, numéros de téléphone et numéros de carte AVANT
l'écriture (défi « aucun renseignement personnel dans les journaux »).
"""

import contextvars
import json
import logging
import re
import sys
from datetime import UTC, datetime

request_id_var: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="-")

_EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
_PHONE = re.compile(r"(?<!\d)(?:\+?1[\s.-]?)?\(?\d{3}\)?[\s.-]?\d{3}[\s.-]?\d{4}(?!\d)")
_CARD = re.compile(r"(?<!\d)(?:\d[ -]?){13,19}(?!\d)")
_BEARER = re.compile(r"(?i)bearer\s+[\w.-]+")


def mask_pii(text: str) -> str:
    text = _BEARER.sub("Bearer [JETON]", text)
    text = _EMAIL.sub("[COURRIEL]", text)
    text = _CARD.sub("[NUMÉRO]", text)
    text = _PHONE.sub("[TÉLÉPHONE]", text)
    return text


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "ts": datetime.now(UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "request_id": request_id_var.get(),
            "msg": mask_pii(record.getMessage()),
        }
        for key in ("method", "path", "status", "duration_ms", "event"):
            if hasattr(record, key):
                data[key] = getattr(record, key)
        if record.exc_info:
            data["exc"] = mask_pii(self.formatException(record.exc_info))
        return json.dumps(data, ensure_ascii=False)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    logging.getLogger("uvicorn.access").disabled = True  # remplacé par notre middleware


logger = logging.getLogger("ql")
