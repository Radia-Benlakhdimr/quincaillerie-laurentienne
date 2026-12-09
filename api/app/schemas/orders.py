import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ORM


class CartItemIn(BaseModel):
    # extra="ignore" : un champ « price » envoyé par un client est simplement ignoré (A-D2)
    model_config = ConfigDict(extra="ignore")
    product_id: int
    quantity: int = Field(ge=1, le=20)


class CartQtyIn(BaseModel):
    quantity: int = Field(ge=1, le=20)


class CartStoreIn(BaseModel):
    store_id: int


class CartMergeLine(BaseModel):
    model_config = ConfigDict(extra="ignore")
    product_id: int
    quantity: int = Field(ge=1, le=1000)  # plafonné à 20 par le serveur lors de la fusion


class CartMergeIn(BaseModel):
    items: list[CartMergeLine] = Field(max_length=100)


class CartLineOut(BaseModel):
    product_id: int
    sku: str
    name_fr: str
    name_en: str
    image_url: str | None
    quantity: int
    unit_price_cents: int
    discount_cents: int
    line_total_cents: int
    available_in_store: bool | None
    availability_status: str | None


class CartOut(BaseModel):
    store_id: int | None
    items: list[CartLineOut]
    subtotal_cents: int
    discount_cents: int
    gst_cents: int
    qst_cents: int
    total_cents: int
    applied_promotions: list[str]
    unavailable_product_ids: list[int]


class CheckoutIn(BaseModel):
    model_config = ConfigDict(extra="ignore")  # total, prix… envoyés par le client : ignorés
    promo_code: str | None = Field(default=None, max_length=40)


class CheckoutOut(BaseModel):
    order_id: uuid.UUID
    number: str
    total_cents: int
    checkout_url: str
    reservation_expires_at: datetime | None


class OrderItemOut(ORM):
    id: int
    product_id: int
    sku_snapshot: str
    product_name_snapshot: str
    quantity: int
    unit_price_cents: int
    prepared: bool


class StatusOut(ORM):
    from_status: str | None
    to_status: str
    created_at: datetime
    note: str | None


class OrderOut(ORM):
    id: uuid.UUID
    number: str
    store_id: int
    status: str
    subtotal_cents: int
    discount_cents: int
    gst_cents: int
    qst_cents: int
    total_cents: int
    created_at: datetime
    reservation_expires_at: datetime | None
    ready_at: datetime | None
    picked_up_at: datetime | None
    items: list[OrderItemOut]
    history: list[StatusOut]


class OrderSummaryOut(ORM):
    id: uuid.UUID
    number: str
    store_id: int
    status: str
    total_cents: int
    created_at: datetime


class StaffOrderOut(OrderOut):
    customer_last_name: str | None
    overdue: bool = False


class PickupQrOut(BaseModel):
    token: str
    expires_at: datetime
    order_number: str
    store_id: int


class PickupValidateIn(BaseModel):
    store_id: int
    token: str | None = Field(default=None, max_length=1000)
    order_number: str | None = Field(default=None, max_length=20)
    last_name: str | None = Field(default=None, max_length=100)


class ItemPreparedIn(BaseModel):
    prepared: bool = True


class CancelIn(BaseModel):
    reason: str = Field(min_length=3, max_length=255)


class ReturnLineIn(BaseModel):
    item_id: int
    quantity: int = Field(ge=1, le=20)
    resellable: bool = True


class ReturnIn(BaseModel):
    lines: list[ReturnLineIn] = Field(min_length=1, max_length=50)
