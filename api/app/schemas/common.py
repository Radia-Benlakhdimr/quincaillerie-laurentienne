from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class ORM(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Page(BaseModel, Generic[T]):
    """Toutes les listes sont paginées (ENF-07) : max 50 éléments par page."""

    items: list[T]
    total: int
    page: int
    size: int


class Message(BaseModel):
    detail: str
    code: str | None = None
