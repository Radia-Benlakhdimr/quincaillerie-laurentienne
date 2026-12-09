import uuid
from typing import Literal

from pydantic import BaseModel, Field


class MeUpdateIn(BaseModel):
    first_name: str | None = Field(default=None, min_length=1, max_length=100)
    last_name: str | None = Field(default=None, min_length=1, max_length=100)
    language: Literal["fr", "en"] | None = None
    marketing_opt_in: bool | None = None


class DeleteRequestIn(BaseModel):
    password: str = Field(min_length=1, max_length=128)
    confirm: Literal["SUPPRIMER", "DELETE"]


class ChatIn(BaseModel):
    message: str = Field(min_length=1, max_length=1000)
    session_id: uuid.UUID | None = None
    language: Literal["fr", "en"] | None = None


class ChatSourceOut(BaseModel):
    title: str
    slug: str
    score: float | None = None


class ChatOut(BaseModel):
    session_id: uuid.UUID
    message_id: int
    answer: str
    sources: list[ChatSourceOut]
    refused: bool
    language: str
    live_data: dict | None = None
    latency_ms: int


class FeedbackIn(BaseModel):
    message_id: int
    session_id: uuid.UUID
    helpful: bool
