import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field

from app.schemas.common import ORM


class InventoryRowOut(BaseModel):
    product_id: int
    sku: str
    name_fr: str
    name_en: str
    brand: str
    store_id: int
    on_hand: int
    reserved: int
    available: int
    reorder_threshold: int
    status: str
    price_cents: int


class ReceiveLineIn(BaseModel):
    product_id: int | None = None
    sku: str | None = Field(default=None, max_length=40)
    quantity: int = Field(ge=1, le=10000)


class ReceiveIn(BaseModel):
    store_id: int
    reference: str = Field(min_length=1, max_length=80)  # no de bordereau
    lines: list[ReceiveLineIn] = Field(min_length=1, max_length=500)


class AdjustIn(BaseModel):
    store_id: int
    product_id: int
    delta: int = Field(ge=-10000, le=10000)
    reason: str = Field(min_length=3, max_length=255)  # motif obligatoire (A-INV-03)


class AdjustOut(BaseModel):
    status: Literal["applied", "pending_approval"]
    request_id: int | None = None
    on_hand: int | None = None


class AdjustmentRequestOut(ORM):
    id: int
    product_id: int
    store_id: int
    delta: int
    reason: str
    status: str
    requested_by: uuid.UUID
    created_at: datetime


class MovementOut(ORM):
    id: int
    type: str
    quantity: int
    reason: str | None
    actor_id: uuid.UUID | None
    order_id: uuid.UUID | None
    created_at: datetime


class ThresholdIn(BaseModel):
    store_id: int
    reorder_threshold: int = Field(ge=0, le=10000)


class DashboardOut(BaseModel):
    store_id: int
    to_prepare: int
    ready: int
    overdue_pickups: int
    low_stock: int
    pending_adjustments: int


class StaffUserIn(BaseModel):
    email: EmailStr
    first_name: str = Field(min_length=1, max_length=100)
    last_name: str = Field(min_length=1, max_length=100)
    role: Literal["clerk", "manager", "admin"]
    store_ids: list[int] = Field(default_factory=list)
    language: Literal["fr", "en"] = "fr"
    temporary_password: str = Field(min_length=12, max_length=128)


class UserPatchIn(BaseModel):
    role: Literal["client", "clerk", "manager", "admin"] | None = None
    store_ids: list[int] | None = None
    is_active: bool | None = None


class AdminUserOut(ORM):
    id: uuid.UUID
    email: str
    role: str
    first_name: str | None
    last_name: str | None
    is_active: bool
    mfa_enabled: bool
    store_ids: list[int]
    created_at: datetime


class PromotionIn(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    type: Literal["percent", "fixed"]
    value: int = Field(gt=0, le=10_000_000)  # percent : centièmes de % ; fixed : cents
    scope: Literal["product", "category", "order"]
    product_id: int | None = None
    category_id: int | None = None
    starts_at: datetime
    ends_at: datetime
    is_active: bool = True
    code: str | None = Field(default=None, min_length=3, max_length=40, pattern=r"^[A-Za-z0-9_-]+$")
    max_uses: int | None = Field(default=None, ge=1, le=1_000_000)


class PromotionOut(ORM):
    id: int
    name: str
    type: str
    value: int
    scope: str
    product_id: int | None
    category_id: int | None
    starts_at: datetime
    ends_at: datetime
    is_active: bool
    code: str | None = None
    max_uses: int | None = None
    used_count: int | None = None


class AuditOut(ORM):
    id: int
    actor_id: uuid.UUID | None
    action: str
    entity: str
    entity_id: str | None
    before: dict | None
    after: dict | None
    created_at: datetime
