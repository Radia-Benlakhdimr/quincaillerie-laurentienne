"""Profil et vie privée (module 7) + agent conversationnel + santé."""

import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from sqlalchemy import select, text, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import CurrentUser, client_ip, current_user, optional_user
from app.core.errors import ApiError, not_found
from app.core.ratelimit import limiter
from app.core.security import utcnow, verify_password
from app.db import get_db
from app.models import ChatFeedback, ChatMessage, ChatSession, Consent
from app.routers.auth import user_out
from app.schemas.auth import UserOut
from app.schemas.common import Message
from app.schemas.me import ChatIn, ChatOut, DeleteRequestIn, FeedbackIn, MeUpdateIn
from app.services import privacy, rag
from app.services.audit import audit
from app.services.auth_service import PRIVACY_POLICY_VERSION

router = APIRouter(tags=["me"])
_s = get_settings()


@router.get("/me", response_model=UserOut)
def me(cu: CurrentUser = Depends(current_user)) -> UserOut:
    return user_out(cu.user)


@router.put("/me", response_model=UserOut)
def update_me(body: MeUpdateIn, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> UserOut:
    u = cu.user
    data = body.model_dump(exclude_unset=True)
    if "marketing_opt_in" in data and data["marketing_opt_in"] != u.marketing_opt_in:
        if data["marketing_opt_in"]:
            db.add(Consent(user_id=u.id, type="marketing", version=PRIVACY_POLICY_VERSION))
        else:
            db.execute(
                update(Consent)
                .where(Consent.user_id == u.id, Consent.type == "marketing", Consent.revoked_at.is_(None))
                .values(revoked_at=utcnow())
            )
    for k, v in data.items():
        setattr(u, k, v)
    db.commit()
    return user_out(u)


@router.get("/me/consents")
def consents(cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(Consent).where(Consent.user_id == cu.id).order_by(Consent.granted_at)).all()
    return [
        {"type": c.type, "version": c.version, "granted_at": c.granted_at, "revoked_at": c.revoked_at} for c in rows
    ]


@router.get("/me/export")
def export(request: Request, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)) -> JSONResponse:
    data = privacy.export_user(db, cu.user)
    audit(db, cu.id, "privacy.export", "user", cu.id, ip=client_ip(request))
    db.commit()
    return JSONResponse(
        data, headers={"Content-Disposition": 'attachment; filename="mes-donnees.json"', "Cache-Control": "no-store"}
    )


@router.post("/me/delete-request", response_model=Message)
def delete_request(
    body: DeleteRequestIn, request: Request, cu: CurrentUser = Depends(current_user), db: Session = Depends(get_db)
) -> Message:
    if cu.user.is_staff:
        raise ApiError(409, "staff_cannot_self_delete", "Les comptes du personnel sont désactivés par l'administrateur")
    if not verify_password(body.password, cu.user.password_hash):
        raise ApiError(401, "invalid_credentials", "Mot de passe invalide")
    privacy.anonymize_user(db, cu.user, client_ip(request))
    db.commit()
    return Message(detail="Compte supprimé. Vos renseignements personnels ont été anonymisés.", code="account_deleted")


# ---------------- Agent conversationnel ----------------
@router.post("/chat/messages", response_model=ChatOut)
@limiter.limit(_s.rate_limit_chat)
def chat(
    request: Request, body: ChatIn, cu: CurrentUser | None = Depends(optional_user), db: Session = Depends(get_db)
) -> ChatOut:
    t0 = time.perf_counter()
    session = db.get(ChatSession, body.session_id) if body.session_id else None
    if session is not None and session.user_id is not None and (cu is None or session.user_id != cu.id):
        session = None  # on ne rattache jamais une session à un autre utilisateur
    lang = body.language or (cu.user.language if cu else None)
    ans = rag.answer(db, body.message, lang)
    if session is None:
        session = ChatSession(user_id=cu.id if cu else None, language=ans.language)
        db.add(session)
        db.flush()
    latency = int((time.perf_counter() - t0) * 1000)
    db.add(ChatMessage(session_id=session.id, role="user", content=rag.mask_for_storage(body.message)))
    msg = ChatMessage(
        session_id=session.id,
        role="assistant",
        content=rag.mask_for_storage(ans.text),
        sources=ans.sources,
        refused=ans.refused,
        latency_ms=latency,
    )
    db.add(msg)
    db.commit()
    return ChatOut(
        session_id=session.id,
        message_id=msg.id,
        answer=ans.text,
        sources=ans.sources,
        refused=ans.refused,
        language=ans.language,
        live_data=ans.live_data,
        latency_ms=latency,
    )


@router.post("/chat/feedback", response_model=Message)
def feedback(body: FeedbackIn, db: Session = Depends(get_db)) -> Message:
    msg = db.get(ChatMessage, body.message_id)
    if msg is None or msg.session_id != body.session_id or msg.role != "assistant":
        raise not_found()
    existing = db.scalar(select(ChatFeedback).where(ChatFeedback.message_id == msg.id))
    if existing:
        existing.rating = 1 if body.helpful else -1
    else:
        db.add(ChatFeedback(message_id=msg.id, rating=1 if body.helpful else -1))
    db.commit()
    return Message(detail="Merci!", code="feedback_saved")


# ---------------- Santé ----------------
@router.get("/health", tags=["health"])
def health(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    return {"status": "ok", "time": utcnow().isoformat(), "version": "1.0.0"}
