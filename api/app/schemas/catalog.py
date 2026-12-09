from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORM


class ImageOut(ORM):
    id: int
    url: str
    alt_fr: str
    alt_en: str
    position: int


class CategoryOut(ORM):
    id: int
    parent_id: int | None
    name_fr: str
    name_en: str
    slug: str


class AvailabilityOut(BaseModel):
    store_id: int
    store_code: str
    store_name: str
    status: str  # in_stock | low_stock | out_of_stock


class ProductOut(ORM):
    id: int
    sku: str
    name_fr: str
    name_en: str
    brand: str
    category_id: int
    price_cents: int
    images: list[ImageOut] = []
    is_active: bool


class ProductDetailOut(ProductOut):
    description_fr: str
    description_en: str
    specs: dict
    category: CategoryOut
    availability: list[AvailabilityOut] = []
    created_at: datetime


class ProductIn(BaseModel):
    sku: str = Field(min_length=3, max_length=40, pattern=r"^[A-Z0-9-]+$")
    name_fr: str = Field(min_length=2, max_length=200)
    name_en: str = Field(min_length=2, max_length=200)
    description_fr: str = Field(default="", max_length=5000)
    description_en: str = Field(default="", max_length=5000)
    brand: str = Field(min_length=1, max_length=80)
    category_id: int
    price_cents: int = Field(ge=0, le=10_000_000)
    specs: dict = Field(default_factory=dict)
    is_active: bool = True


class ProductPatch(BaseModel):
    name_fr: str | None = Field(default=None, min_length=2, max_length=200)
    name_en: str | None = Field(default=None, min_length=2, max_length=200)
    description_fr: str | None = Field(default=None, max_length=5000)
    description_en: str | None = Field(default=None, max_length=5000)
    brand: str | None = Field(default=None, min_length=1, max_length=80)
    category_id: int | None = None
    price_cents: int | None = Field(default=None, ge=0, le=10_000_000)
    specs: dict | None = None
    is_active: bool | None = None


class CategoryIn(BaseModel):
    parent_id: int | None = None
    name_fr: str = Field(min_length=2, max_length=120)
    name_en: str = Field(min_length=2, max_length=120)
    slug: str = Field(min_length=2, max_length=120, pattern=r"^[a-z0-9-]+$")


class StoreOut(ORM):
    id: int
    code: str
    name: str
    address: str
    phone: str
    opening_hours: dict


class ReviewIn(BaseModel):
    rating: int = Field(ge=1, le=5)
    comment: str = Field(default="", max_length=2000)


class ReviewOut(ORM):
    id: int
    product_id: int
    rating: int
    comment: str
    status: str
    created_at: datetime
