"""Routes du personnel (application de bureau) : préparation, cueillette, stocks.

Chaque route vérifie : rôle + MFA (dépendance) ET magasin affecté (check_store_access).
"""

import csv
import io
import uuid

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.deps import CurrentUser, check_store_access, client_ip, manager_up, staff_any
from app.core.errors import bad_request, conflict, not_found
from app.core.security import utcnow
from app.db import get_db
from app.models import AdjustmentRequest, Inventory, Order, Product, StockMovement
from app.schemas.common import Page
from app.schemas.orders import CancelIn, ItemPreparedIn, PickupValidateIn, ReturnIn, StaffOrderOut
from app.schemas.staff import (
    AdjustIn,
    AdjustmentRequestOut,
    AdjustOut,
    DashboardOut,
    InventoryRowOut,
    MovementOut,
    ReceiveIn,
    ThresholdIn,
)
from app.services import inventory as inv_svc
from app.services import orders as order_svc
from app.services.audit import audit

router = APIRouter(prefix="/staff", tags=["staff"])


def _staff_order(o: Order) -> StaffOrderOut:
    out = StaffOrderOut.model_validate(o)
    if o.status == "ready_for_pickup" and o.ready_at:
        from datetime import timedelta

        out.overdue = o.ready_at < utcnow() - timedelta(days=get_settings().unpicked_days)
    return out


def _scope(cu: CurrentUser) -> list[int] | None:
    return None if cu.role == "admin" else cu.store_ids


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(store_id: int, cu: CurrentUser = Depends(staff_any), db: Session = Depends(get_db)) -> DashboardOut:
    check_store_access(cu, store_id)
    counts = order_svc.count_by_status(db, store_id)
    pending = (
        db.scalar(
            select(func.count())
            .select_from(AdjustmentRequest)
            .where(AdjustmentRequest.store_id == store_id, AdjustmentRequest.status == "pending")
        )
        or 0
    )
    return DashboardOut(
        store_id=store_id,
        to_prepare=counts.get("paid", 0) + counts.get("preparing", 0),
        ready=counts.get("ready_for_pickup", 0),
        overdue_pickups=len(order_svc.overdue_pickups(db, store_id)),
        low_stock=inv_svc.count_low_stock(db, store_id),
        pending_adjustments=pending,
    )


@router.get("/orders", response_model=Page[StaffOrderOut])
def store_orders(
    store_id: int = Query(..., alias="store"),
    status: str | None = Query(
        None,
        pattern="^(paid|preparing|ready_for_pickup|picked_up|cancelled|refunded|pending_payment|expired|to_prepare|overdue)$",
    ),
    q: str | None = Query(None, max_length=40),
    page: int = Query(1, ge=1),
    size: int = Query(25, ge=1, le=50),
    cu: CurrentUser = Depends(staff_any),
    db: Session = Depends(get_db),
) -> Page[StaffOrderOut]:
    check_store_access(cu, store_id)
    base = select(Order).where(Order.store_id == store_id)
    if status == "to_prepare":
        base = base.where(Order.status.in_(("paid", "preparing")))
    elif status == "overdue":
        ids = [o.id for o in order_svc.overdue_pickups(db, store_id)]
        base = base.where(Order.id.in_(ids or [uuid.uuid4()]))
    elif status:
        base = base.where(Order.status == status)
    if q:
        base = base.where(or_(Order.number.ilike(f"%{q}%"), Order.customer_last_name.ilike(f"%{q}%")))
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(base.order_by(Order.created_at).offset((page - 1) * size).limit(size)).all()
    return Page(items=[_staff_order(o) for o in rows], total=total, page=page, size=size)


@router.get("/orders/{order_id}", response_model=StaffOrderOut)
def store_order(
    order_id: uuid.UUID, cu: CurrentUser = Depends(staff_any), db: Session = Depends(get_db)
) -> StaffOrderOut:
    return _staff_order(order_svc.staff_get_order(db, order_id, _scope(cu)))


@router.post("/orders/{order_id}/items/{item_id}/prepared", response_model=StaffOrderOut)
def item_prepared(
    order_id: uuid.UUID,
    item_id: int,
    body: ItemPreparedIn,
    cu: CurrentUser = Depends(staff_any),
    db: Session = Depends(get_db),
) -> StaffOrderOut:
    order = order_svc.staff_get_order(db, order_id, _scope(cu), lock=True)
    return _staff_order(order_svc.set_item_prepared(db, order, item_id, body.prepared, cu.id))


@router.post("/orders/{order_id}/ready", response_model=StaffOrderOut)
def ready(order_id: uuid.UUID, cu: CurrentUser = Depends(staff_any), db: Session = Depends(get_db)) -> StaffOrderOut:
    order = order_svc.staff_get_order(db, order_id, _scope(cu), lock=True)
    return _staff_order(order_svc.mark_ready(db, order, cu.id))


@router.post("/orders/{order_id}/cancel", response_model=StaffOrderOut)
def manager_cancel(
    order_id: uuid.UUID,
    body: CancelIn,
    request: Request,
    cu: CurrentUser = Depends(manager_up),
    db: Session = Depends(get_db),
) -> StaffOrderOut:
    order = order_svc.staff_get_order(db, order_id, _scope(cu), lock=True)
    return _staff_order(order_svc.cancel_by_manager(db, cu.user, order, body.reason, client_ip(request)))


@router.post("/orders/{order_id}/return", response_model=StaffOrderOut)
def order_return(
    order_id: uuid.UUID,
    body: ReturnIn,
    request: Request,
    cu: CurrentUser = Depends(staff_any),
    db: Session = Depends(get_db),
) -> StaffOrderOut:
    order = order_svc.staff_get_order(db, order_id, _scope(cu), lock=True)
    lines = [(line.item_id, line.quantity, line.resellable) for line in body.lines]
    return _staff_order(order_svc.process_return(db, cu.user, order, lines, client_ip(request)))


@router.post("/pickups/validate", response_model=StaffOrderOut)
def validate_pickup(
    body: PickupValidateIn,
    request: Request,
    cu: CurrentUser = Depends(staff_any),
    db: Session = Depends(get_db),
) -> StaffOrderOut:
    check_store_access(cu, body.store_id)  # A-D4 : commis du magasin 1 ≠ magasin 2
    order = order_svc.validate_pickup(
        db, cu.user, body.store_id, body.token, body.order_number, body.last_name, client_ip(request)
    )
    return _staff_order(order)


# ---------------- Stocks ----------------
def _inv_rows(db: Session, store_id: int, q: str | None, low: bool, page: int, size: int):
    base = (
        select(Inventory, Product)
        .join(Product, Product.id == Inventory.product_id)
        .where(Inventory.store_id == store_id)
    )
    if q:
        base = base.where(
            or_(
                Product.sku.ilike(f"%{q}%"),
                Product.name_fr.ilike(f"%{q}%"),
                Product.name_en.ilike(f"%{q}%"),
                Product.brand.ilike(f"%{q}%"),
            )
        )
    if low:
        base = base.where(Inventory.on_hand - Inventory.reserved <= Inventory.reorder_threshold)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.execute(base.order_by(Product.sku).offset((page - 1) * size).limit(size)).all()
    return total, [
        InventoryRowOut(
            product_id=p.id,
            sku=p.sku,
            name_fr=p.name_fr,
            name_en=p.name_en,
            brand=p.brand,
            store_id=i.store_id,
            on_hand=i.on_hand,
            reserved=i.reserved,
            available=i.available,
            reorder_threshold=i.reorder_threshold,
            status=inv_svc.availability_label(i),
            price_cents=p.price_cents,
        )
        for i, p in rows
    ]


@router.get("/inventory", response_model=Page[InventoryRowOut])
def inventory(
    store_id: int,
    q: str | None = Query(None, max_length=80),
    low_stock: bool = False,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=50),
    cu: CurrentUser = Depends(staff_any),
    db: Session = Depends(get_db),
) -> Page[InventoryRowOut]:
    check_store_access(cu, store_id)
    total, items = _inv_rows(db, store_id, q, low_stock, page, size)
    return Page(items=items, total=total, page=page, size=size)


@router.get("/inventory/low-stock.csv")
def low_stock_csv(
    store_id: int, cu: CurrentUser = Depends(staff_any), db: Session = Depends(get_db)
) -> StreamingResponse:
    """A-INV-04 : liste exportable en CSV (séparateur ; pour Excel français)."""
    check_store_access(cu, store_id)
    buf = io.StringIO()
    w = csv.writer(buf, delimiter=";")
    w.writerow(["sku", "produit", "marque", "en_main", "reserve", "disponible", "seuil"])
    page = 1
    while True:
        _, rows = _inv_rows(db, store_id, None, True, page, 50)
        for r in rows:
            # Neutralise les formules Excel (injection CSV) : =, +, -, @
            name = r.name_fr if not r.name_fr.startswith(("=", "+", "-", "@")) else "'" + r.name_fr
            w.writerow([r.sku, name, r.brand, r.on_hand, r.reserved, r.available, r.reorder_threshold])
        if len(rows) < 50:
            break
        page += 1
    return StreamingResponse(
        iter(["﻿" + buf.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="stock-faible-magasin-{store_id}.csv"'},
    )


@router.get("/inventory/{product_id}/movements", response_model=Page[MovementOut])
def movements(
    product_id: int,
    store_id: int,
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=50),
    cu: CurrentUser = Depends(staff_any),
    db: Session = Depends(get_db),
) -> Page[MovementOut]:
    check_store_access(cu, store_id)
    base = select(StockMovement).where(StockMovement.product_id == product_id, StockMovement.store_id == store_id)
    total = db.scalar(select(func.count()).select_from(base.subquery())) or 0
    rows = db.scalars(base.order_by(StockMovement.id.desc()).offset((page - 1) * size).limit(size)).all()
    return Page(items=rows, total=total, page=page, size=size)


@router.post("/inventory/receive")
def receive(
    body: ReceiveIn, request: Request, cu: CurrentUser = Depends(manager_up), db: Session = Depends(get_db)
) -> dict:
    """A-INV-02 : réception de marchandise par le gérant."""
    check_store_access(cu, body.store_id)
    lines = []
    for line in body.lines:
        pid = line.product_id
        if pid is None and line.sku:
            pid = db.scalar(select(Product.id).where(Product.sku == line.sku.upper()))
        if pid is None:
            raise bad_request("unknown_product", "Produit inconnu", {"sku": line.sku})
        lines.append((pid, line.quantity))
    n = inv_svc.receive(db, body.store_id, lines, cu.id, body.reference)
    audit(
        db,
        cu.id,
        "inventory.receive",
        "store",
        body.store_id,
        after={"reference": body.reference, "lines": len(lines)},
        ip=client_ip(request),
    )
    db.commit()
    return {"received_lines": n}


def _is_big(db: Session, product_id: int, delta: int) -> bool:
    s = get_settings()
    price = db.scalar(select(Product.price_cents).where(Product.id == product_id)) or 0
    return abs(delta) >= s.adjustment_threshold_units or abs(delta) * price >= s.adjustment_threshold_cents


@router.post("/inventory/adjust", response_model=AdjustOut)
def adjust(
    body: AdjustIn, request: Request, cu: CurrentUser = Depends(staff_any), db: Session = Depends(get_db)
) -> AdjustOut:
    """A-INV-03 : motif obligatoire ; au-delà du seuil, un commis crée une demande d'approbation."""
    check_store_access(cu, body.store_id)
    if body.delta == 0:
        raise bad_request("invalid_quantity", "Ajustement nul")
    if cu.role == "clerk" and _is_big(db, body.product_id, body.delta):
        req = AdjustmentRequest(
            product_id=body.product_id, store_id=body.store_id, delta=body.delta, reason=body.reason, requested_by=cu.id
        )
        db.add(req)
        db.flush()
        audit(
            db,
            cu.id,
            "inventory.adjust_requested",
            "inventory",
            f"{body.product_id}/{body.store_id}",
            after={"delta": body.delta, "reason": body.reason},
            ip=client_ip(request),
        )
        db.commit()
        return AdjustOut(status="pending_approval", request_id=req.id)
    inv = inv_svc.apply_adjustment(db, body.store_id, body.product_id, body.delta, body.reason, cu.id)
    audit(
        db,
        cu.id,
        "inventory.adjust",
        "inventory",
        f"{body.product_id}/{body.store_id}",
        before={"on_hand": inv.on_hand - body.delta},
        after={"on_hand": inv.on_hand, "reason": body.reason},
        ip=client_ip(request),
    )
    db.commit()
    return AdjustOut(status="applied", on_hand=inv.on_hand)


@router.get("/inventory/adjustments", response_model=list[AdjustmentRequestOut])
def adjustment_requests(store_id: int, cu: CurrentUser = Depends(manager_up), db: Session = Depends(get_db)) -> list:
    check_store_access(cu, store_id)
    return list(
        db.scalars(
            select(AdjustmentRequest)
            .where(AdjustmentRequest.store_id == store_id, AdjustmentRequest.status == "pending")
            .order_by(AdjustmentRequest.created_at)
            .limit(50)
        )
    )


@router.post("/inventory/adjustments/{req_id}/{decision}", response_model=AdjustOut)
def decide(
    req_id: int,
    decision: str,
    request: Request,
    cu: CurrentUser = Depends(manager_up),
    db: Session = Depends(get_db),
) -> AdjustOut:
    if decision not in ("approve", "reject"):
        raise not_found()
    req = db.scalar(select(AdjustmentRequest).where(AdjustmentRequest.id == req_id).with_for_update())
    if req is None:
        raise not_found()
    check_store_access(cu, req.store_id)
    if req.status != "pending":
        raise conflict("already_decided", "Demande déjà traitée")
    if req.requested_by == cu.id:
        raise conflict("self_approval", "Vous ne pouvez pas approuver votre propre demande")
    req.decided_by, req.decided_at = cu.id, utcnow()
    if decision == "reject":
        req.status = "rejected"
        audit(db, cu.id, "inventory.adjust_rejected", "adjustment_request", req.id, ip=client_ip(request))
        db.commit()
        return AdjustOut(status="applied", request_id=req.id)
    inv = inv_svc.apply_adjustment(db, req.store_id, req.product_id, req.delta, req.reason, req.requested_by)
    req.status = "approved"
    audit(
        db,
        cu.id,
        "inventory.adjust_approved",
        "adjustment_request",
        req.id,
        after={"delta": req.delta, "on_hand": inv.on_hand},
        ip=client_ip(request),
    )
    db.commit()
    return AdjustOut(status="applied", request_id=req.id, on_hand=inv.on_hand)


@router.put("/inventory/{product_id}/threshold", response_model=InventoryRowOut)
def set_threshold(
    product_id: int,
    body: ThresholdIn,
    cu: CurrentUser = Depends(manager_up),
    db: Session = Depends(get_db),
) -> InventoryRowOut:
    check_store_access(cu, body.store_id)
    inv = db.get(Inventory, (product_id, body.store_id))
    if inv is None:
        raise not_found()
    inv.reorder_threshold = body.reorder_threshold
    db.commit()
    p = db.get(Product, product_id)
    return InventoryRowOut(
        product_id=p.id,
        sku=p.sku,
        name_fr=p.name_fr,
        name_en=p.name_en,
        brand=p.brand,
        store_id=inv.store_id,
        on_hand=inv.on_hand,
        reserved=inv.reserved,
        available=inv.available,
        reorder_threshold=inv.reorder_threshold,
        status=inv_svc.availability_label(inv),
        price_cents=p.price_cents,
    )
