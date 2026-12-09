"""Administration (module 6) — rôle administrateur + MFA."""

import uuid
from datetime import date
from pathlib import Path

from fastapi import APIRouter, Depends, File, Query, Request, UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import CurrentUser, admin_only, client_ip
from app.core.errors import bad_request, conflict, not_found
from app.core.security import hash_password, password_problems, utcnow
from app.db import get_db
from app.models import (
    AuditLog,
    Category,
    ChatFeedback,
    ChatMessage,
    KbDocument,
    Product,
    ProductImage,
    PromoCode,
    Promotion,
    Review,
    StaffAssignment,
    Store,
    User,
)
from app.schemas.catalog import (
    CategoryIn,
    CategoryOut,
    ProductDetailOut,
    ProductIn,
    ProductOut,
    ProductPatch,
    ReviewOut,
)
from app.schemas.common import Page
from app.schemas.staff import AdminUserOut, AuditOut, PromotionIn, PromotionOut, StaffUserIn, UserPatchIn
from app.services import catalog, rag, reports
from app.services.audit import audit
from app.services.auth_service import revoke_all

router = APIRouter(prefix="/admin", tags=["admin"])

_TRACKED = ("name_fr", "name_en", "price_cents", "is_active", "brand", "category_id")


# ---------------- Produits ----------------
@router.get("/products", response_model=Page[ProductOut])
def list_products(
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=50),
    q: str | None = None,
    cu: CurrentUser = Depends(admin_only),
    db: Session = Depends(get_db),
) -> Page[ProductOut]:
    items, total = catalog.list_products(
        db, page, size, q=q, sort="name" if not q else "relevance", include_inactive=True
    )
    return Page(items=items, total=total, page=page, size=size)


@router.post("/products", response_model=ProductDetailOut, status_code=201)
def create_product(
    body: ProductIn, request: Request, cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)
) -> Product:
    if db.scalar(select(Product).where(Product.sku == body.sku)):
        raise conflict("sku_exists", "Ce SKU existe déjà")
    if db.get(Category, body.category_id) is None:
        raise bad_request("category_invalid", "Catégorie inconnue")
    p = Product(**body.model_dump())
    db.add(p)
    db.flush()
    from app.models import Inventory

    for store in db.scalars(select(Store)):
        db.add(Inventory(product_id=p.id, store_id=store.id, on_hand=0, reserved=0, reorder_threshold=5))
    audit(
        db,
        cu.id,
        "product.create",
        "product",
        p.id,
        after=body.model_dump(include=set(_TRACKED)),
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(p)
    return p


@router.patch("/products/{product_id}", response_model=ProductDetailOut)
def update_product(
    product_id: int,
    body: ProductPatch,
    request: Request,
    cu: CurrentUser = Depends(admin_only),
    db: Session = Depends(get_db),
) -> Product:
    p = db.get(Product, product_id)
    if p is None:
        raise not_found()
    changes = body.model_dump(exclude_unset=True)
    before = {k: getattr(p, k) for k in changes if k in _TRACKED}
    for k, v in changes.items():
        setattr(p, k, v)
    # Les commandes passées gardent leur prix (RA-A-09) : order_items a son propre instantané.
    audit(
        db,
        cu.id,
        "product.update",
        "product",
        p.id,
        before=before,
        after={k: v for k, v in changes.items() if k in _TRACKED},
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(p)
    return p


@router.delete("/products/{product_id}", status_code=204)
def deactivate_product(
    product_id: int, request: Request, cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)
) -> None:
    """Désactivation logique : les commandes passées référencent encore le produit."""
    p = db.get(Product, product_id)
    if p is None:
        raise not_found()
    p.is_active = False
    audit(db, cu.id, "product.deactivate", "product", p.id, ip=client_ip(request))
    db.commit()


_MAGIC = {b"\x89PNG\r\n\x1a\n": "png", b"\xff\xd8\xff": "jpg", b"RIFF": "webp"}


@router.post("/products/{product_id}/images", response_model=ProductDetailOut)
async def upload_image(
    product_id: int,
    file: UploadFile = File(...),
    alt_fr: str = "",
    alt_en: str = "",
    cu: CurrentUser = Depends(admin_only),
    db: Session = Depends(get_db),
) -> Product:
    """Validation du TYPE RÉEL (octets magiques, pas l'extension) et de la taille (A-ADM-01)."""
    s = get_settings()
    p = db.get(Product, product_id)
    if p is None:
        raise not_found()
    data = await file.read(s.max_image_bytes + 1)
    if len(data) > s.max_image_bytes:
        raise bad_request("file_too_large", "Image trop lourde (2 Mo max)")
    ext = next((e for sig, e in _MAGIC.items() if data.startswith(sig)), None)
    if ext == "webp" and data[8:12] != b"WEBP":
        ext = None
    if ext is None:
        raise bad_request("file_type", "Formats acceptés : PNG, JPEG, WebP")
    name = f"{uuid.uuid4().hex}.{ext}"  # nom généré : aucun chemin fourni par l'utilisateur
    Path(s.media_dir).mkdir(parents=True, exist_ok=True)
    (Path(s.media_dir) / name).write_bytes(data)
    p.images.append(
        ProductImage(
            url=f"/media/{name}",
            alt_fr=alt_fr[:200] or p.name_fr,
            alt_en=alt_en[:200] or p.name_en,
            position=len(p.images),
        )
    )
    audit(db, cu.id, "product.image_upload", "product", p.id)
    db.commit()
    db.refresh(p)
    return p


@router.delete("/products/{product_id}/images/{image_id}", status_code=204)
def delete_image(
    product_id: int, image_id: int, cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)
) -> None:
    img = db.get(ProductImage, image_id)
    if img is None or img.product_id != product_id:
        raise not_found()
    db.delete(img)
    db.commit()


# ---------------- Catégories ----------------
@router.post("/categories", response_model=CategoryOut, status_code=201)
def create_category(body: CategoryIn, cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)) -> Category:
    if db.scalar(select(Category).where(Category.slug == body.slug)):
        raise conflict("slug_exists", "Ce slug existe déjà")
    c = Category(**body.model_dump())
    db.add(c)
    audit(db, cu.id, "category.create", "category", body.slug)
    db.commit()
    return c


@router.patch("/categories/{category_id}", response_model=CategoryOut)
def update_category(
    category_id: int, body: CategoryIn, cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)
) -> Category:
    c = db.get(Category, category_id)
    if c is None:
        raise not_found()
    if body.parent_id == category_id:
        raise bad_request("category_cycle", "Une catégorie ne peut pas être son propre parent")
    for k, v in body.model_dump().items():
        setattr(c, k, v)
    audit(db, cu.id, "category.update", "category", c.id)
    db.commit()
    return c


@router.delete("/categories/{category_id}", status_code=204)
def delete_category(category_id: int, cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)) -> None:
    c = db.get(Category, category_id)
    if c is None:
        raise not_found()
    used = db.scalar(select(func.count()).select_from(Product).where(Product.category_id == category_id))
    children = db.scalar(select(func.count()).select_from(Category).where(Category.parent_id == category_id))
    if used or children:
        raise conflict("category_in_use", "Catégorie utilisée par des produits ou sous-catégories")
    db.delete(c)
    audit(db, cu.id, "category.delete", "category", category_id)
    db.commit()


# ---------------- Utilisateurs ----------------
def _user_out(u: User) -> AdminUserOut:
    return AdminUserOut(
        id=u.id,
        email=u.email,
        role=u.role,
        first_name=u.first_name,
        last_name=u.last_name,
        is_active=u.is_active,
        mfa_enabled=u.mfa_enabled,
        store_ids=u.store_ids,
        created_at=u.created_at,
    )


@router.get("/users", response_model=Page[AdminUserOut])
def list_users(
    role: str | None = None,
    q: str | None = Query(None, max_length=80),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=50),
    cu: CurrentUser = Depends(admin_only),
    db: Session = Depends(get_db),
) -> Page[AdminUserOut]:
    base = select(User).where(User.anonymized_at.is_(None))
    if role:
        base = base.where(User.role == role)
    if q:
        base = base.where(User.email.ilike(f"%{q}%") | User.last_name.ilike(f"%{q}%"))
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(base.order_by(User.created_at.desc()).offset((page - 1) * size).limit(size)).all()
    return Page(items=[_user_out(u) for u in rows], total=total, page=page, size=size)


@router.post("/users", response_model=AdminUserOut, status_code=201)
def create_staff(
    body: StaffUserIn, request: Request, cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)
) -> AdminUserOut:
    if db.scalar(select(User).where(User.email == body.email)):
        raise conflict("email_exists", "Ce courriel est déjà utilisé")
    problems = password_problems(body.temporary_password, body.email)
    if problems:
        raise bad_request("weak_password", "Mot de passe trop faible", {"problems": problems})
    if body.role in ("clerk", "manager") and not body.store_ids:
        raise bad_request("store_required", "Un commis ou un gérant doit être affecté à un magasin")
    u = User(
        email=body.email,
        password_hash=hash_password(body.temporary_password),
        role=body.role,
        first_name=body.first_name,
        last_name=body.last_name,
        language=body.language,
        email_verified_at=utcnow(),
    )
    db.add(u)
    db.flush()
    for sid in body.store_ids:
        if db.get(Store, sid) is None:
            raise bad_request("store_invalid", "Magasin inconnu")
        db.add(StaffAssignment(user_id=u.id, store_id=sid))
    audit(
        db,
        cu.id,
        "user.create_staff",
        "user",
        u.id,
        after={"role": body.role, "stores": body.store_ids},
        ip=client_ip(request),
    )
    db.commit()
    db.refresh(u)
    return _user_out(u)


@router.patch("/users/{user_id}", response_model=AdminUserOut)
def update_user(
    user_id: uuid.UUID,
    body: UserPatchIn,
    request: Request,
    cu: CurrentUser = Depends(admin_only),
    db: Session = Depends(get_db),
) -> AdminUserOut:
    """Aucune suppression définitive du personnel (A-ADM-02) : désactivation seulement."""
    u = db.get(User, user_id)
    if u is None:
        raise not_found()
    if u.id == cu.id and (body.role not in (None, "admin") or body.is_active is False):
        raise conflict("self_lockout", "Vous ne pouvez pas retirer vos propres droits")
    before = {"role": u.role, "stores": u.store_ids, "is_active": u.is_active}
    if body.role is not None:
        u.role = body.role
    if body.store_ids is not None:
        db.execute(delete(StaffAssignment).where(StaffAssignment.user_id == u.id))
        for sid in body.store_ids:
            db.add(StaffAssignment(user_id=u.id, store_id=sid))
    if body.is_active is not None:
        u.is_active = body.is_active
    if body.role is not None or body.is_active is False or body.store_ids is not None:
        revoke_all(db, u.id)  # force une nouvelle connexion avec les nouveaux droits
    db.flush()
    db.refresh(u)
    audit(
        db,
        cu.id,
        "user.update",
        "user",
        u.id,
        before=before,
        after={"role": u.role, "stores": u.store_ids, "is_active": u.is_active},
        ip=client_ip(request),
    )
    db.commit()
    return _user_out(u)


# ---------------- Promotions ----------------
def _promo_out(p: Promotion, code: PromoCode | None) -> PromotionOut:
    out = PromotionOut.model_validate(p)
    if code:
        out.code, out.max_uses, out.used_count = code.code, code.max_uses, code.used_count
    return out


@router.get("/promotions", response_model=list[PromotionOut])
def list_promotions(cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)) -> list[PromotionOut]:
    promos = db.scalars(select(Promotion).order_by(Promotion.starts_at.desc()).limit(200)).all()
    codes = {c.promotion_id: c for c in db.scalars(select(PromoCode))}
    return [_promo_out(p, codes.get(p.id)) for p in promos]


@router.post("/promotions", response_model=PromotionOut, status_code=201)
def create_promotion(
    body: PromotionIn, request: Request, cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)
) -> PromotionOut:
    if body.ends_at <= body.starts_at:
        raise bad_request("dates_invalid", "La fin doit suivre le début")
    if body.type == "percent" and body.value > 10000:
        raise bad_request("value_invalid", "Pourcentage > 100 %")
    if body.scope == "product" and not body.product_id or body.scope == "category" and not body.category_id:
        raise bad_request("scope_invalid", "Cible manquante")
    if body.scope == "order" and not body.code:
        raise bad_request("scope_invalid", "Une promotion sur la commande exige un code")
    p = Promotion(**body.model_dump(exclude={"code", "max_uses"}))
    db.add(p)
    db.flush()
    code = None
    if body.code:
        if db.scalar(select(PromoCode).where(PromoCode.code == body.code)):
            raise conflict("code_exists", "Ce code existe déjà")
        code = PromoCode(code=body.code, promotion_id=p.id, max_uses=body.max_uses or 100)
        db.add(code)
    audit(db, cu.id, "promotion.create", "promotion", p.id, after=body.model_dump(mode="json"), ip=client_ip(request))
    db.commit()
    return _promo_out(p, code)


@router.patch("/promotions/{promo_id}/active", response_model=PromotionOut)
def toggle_promotion(
    promo_id: int, active: bool, cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)
) -> PromotionOut:
    p = db.get(Promotion, promo_id)
    if p is None:
        raise not_found()
    p.is_active = active
    audit(db, cu.id, "promotion.toggle", "promotion", p.id, after={"is_active": active})
    db.commit()
    return _promo_out(p, db.scalar(select(PromoCode).where(PromoCode.promotion_id == p.id)))


# ---------------- Avis (modération) ----------------
@router.get("/reviews", response_model=list[ReviewOut])
def pending_reviews(cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)) -> list[Review]:
    return list(db.scalars(select(Review).where(Review.status == "pending").order_by(Review.created_at).limit(50)))


@router.post("/reviews/{review_id}/{decision}", response_model=ReviewOut)
def moderate(
    review_id: int, decision: str, cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)
) -> Review:
    r = db.get(Review, review_id)
    if r is None or decision not in ("approve", "reject"):
        raise not_found()
    r.status = "approved" if decision == "approve" else "rejected"
    audit(db, cu.id, f"review.{decision}", "review", r.id)
    db.commit()
    return r


# ---------------- Rapports et audit ----------------
@router.get("/reports/summary")
def report_summary(
    start: date | None = None,
    end: date | None = None,
    cu: CurrentUser = Depends(admin_only),
    db: Session = Depends(get_db),
) -> dict:
    return reports.summary(db, start, end)


@router.get("/reports/sales-by-day")
def report_sales(
    start: date | None = None,
    end: date | None = None,
    cu: CurrentUser = Depends(admin_only),
    db: Session = Depends(get_db),
) -> list[dict]:
    return reports.sales_by_day(db, start, end)


@router.get("/reports/top-products")
def report_top(
    start: date | None = None,
    end: date | None = None,
    cu: CurrentUser = Depends(admin_only),
    db: Session = Depends(get_db),
) -> list[dict]:
    return reports.top_products(db, start, end)


@router.get("/audit", response_model=Page[AuditOut])
def audit_logs(
    action: str | None = Query(None, max_length=60),
    entity: str | None = Query(None, max_length=60),
    actor_id: uuid.UUID | None = None,
    start: date | None = None,
    end: date | None = None,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=50),
    cu: CurrentUser = Depends(admin_only),
    db: Session = Depends(get_db),
) -> Page[AuditOut]:
    base = select(AuditLog)
    if action:
        base = base.where(AuditLog.action.ilike(f"{action}%"))
    if entity:
        base = base.where(AuditLog.entity == entity)
    if actor_id:
        base = base.where(AuditLog.actor_id == actor_id)
    if start:
        base = base.where(AuditLog.created_at >= start)
    if end:
        base = base.where(func.date(AuditLog.created_at) <= end)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(base.order_by(AuditLog.id.desc()).offset((page - 1) * size).limit(size)).all()
    return Page(items=rows, total=total, page=page, size=size)


# ---------------- Base de connaissances (A-ADM-05) ----------------
def _sources_dir() -> Path:
    return Path(__file__).resolve().parents[3] / "rag" / "sources"


@router.get("/kb")
def kb_status(cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)) -> dict:
    docs = db.scalars(select(KbDocument).order_by(KbDocument.slug)).all()
    fb = db.execute(select(ChatFeedback.rating, func.count()).group_by(ChatFeedback.rating)).all()
    refused = db.scalar(select(func.count()).select_from(ChatMessage).where(ChatMessage.refused.is_(True))) or 0
    answered = db.scalar(select(func.count()).select_from(ChatMessage).where(ChatMessage.role == "assistant")) or 0
    return {
        "documents": [
            {
                "slug": d.slug,
                "title": d.title,
                "language": d.language,
                "category": d.category,
                "version": d.version,
                "updated_at": d.updated_at.isoformat(),
            }
            for d in docs
        ],
        "feedback": {"helpful": dict(fb).get(1, 0), "not_helpful": dict(fb).get(-1, 0)},
        "answers": answered,
        "refusals": refused,
    }


@router.post("/kb/documents", status_code=201)
async def kb_upload(
    file: UploadFile = File(...), cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)
) -> dict:
    """Téléverse/remplace un document Markdown approuvé puis l'ingère."""
    name = Path(file.filename or "").name
    if not name.endswith(".md") or not name.replace("-", "").replace("_", "").replace(".md", "").isalnum():
        raise bad_request("file_type", "Fichier .md avec un nom simple (lettres, chiffres, - _)")
    data = await file.read(200_000)
    try:
        content = data.decode("utf-8")
    except UnicodeDecodeError:
        raise bad_request("file_encoding", "Le fichier doit être en UTF-8") from None
    path = _sources_dir() / name
    path.write_text(content, encoding="utf-8")
    result = rag.ingest_file(db, path, force=True)
    audit(db, cu.id, "kb.upload", "kb_document", name)
    db.commit()
    return {"file": name, "result": result}


@router.post("/kb/reindex")
def kb_reindex(force: bool = False, cu: CurrentUser = Depends(admin_only), db: Session = Depends(get_db)) -> dict:
    stats = rag.ingest_directory(db, _sources_dir(), force=force)
    audit(db, cu.id, "kb.reindex", "kb", None, after=stats)
    db.commit()
    return stats
