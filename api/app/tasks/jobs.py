"""Tâches planifiées exécutées en arrière-plan par l'API (une boucle asyncio).

- expiration des réservations non payées (RA-A-02, 15 min) ;
- purge des conversations de l'agent après 90 jours (conservation limitée, Loi 25) ;
- purge des jetons expirés.

En production à plusieurs instances, la même fonction peut être appelée par un
« cron job » de l'hébergeur (scripts/run_jobs.py) ; les verrous FOR UPDATE rendent
l'exécution concurrente sans danger.
"""

import asyncio
import logging
from datetime import timedelta

from sqlalchemy import delete

from app.core.config import get_settings
from app.core.security import utcnow
from app.db import SessionLocal
from app.models import ChatSession, EmailVerificationToken, PasswordResetToken, RefreshToken
from app.services.orders import expire_stale_reservations

log = logging.getLogger("ql.jobs")


def run_once() -> dict:
    s = get_settings()
    db = SessionLocal()
    try:
        expired = expire_stale_reservations(db)
        cutoff = utcnow() - timedelta(days=s.chat_retention_days)
        purged = db.execute(delete(ChatSession).where(ChatSession.created_at < cutoff)).rowcount
        now = utcnow()
        db.execute(delete(RefreshToken).where(RefreshToken.expires_at < now - timedelta(days=1)))
        db.execute(delete(PasswordResetToken).where(PasswordResetToken.expires_at < now - timedelta(days=1)))
        db.execute(delete(EmailVerificationToken).where(EmailVerificationToken.expires_at < now - timedelta(days=1)))
        db.commit()
        return {"expired_orders": expired, "purged_chat_sessions": purged}
    finally:
        db.close()


async def loop() -> None:
    interval = get_settings().job_interval_seconds
    while True:
        try:
            result = await asyncio.to_thread(run_once)
            if any(result.values()):
                log.info(f"jobs: {result}", extra={"event": "jobs.run"})
        except Exception:  # noqa: BLE001
            log.exception("jobs failed", extra={"event": "jobs.error"})
        await asyncio.sleep(interval)
