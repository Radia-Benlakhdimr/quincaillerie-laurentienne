import uuid

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base


class Store(Base):
    __tablename__ = "stores"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(10), unique=True, nullable=False)  # SJ, SA, MT
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    address: Mapped[str] = mapped_column(String(255), nullable=False)
    phone: Mapped[str] = mapped_column(String(30), nullable=False)
    # {"mon": ["08:00","21:00"], ...}
    opening_hours: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict)


class StaffAssignment(Base):
    """Commis / gérant ↔ magasin (un employé peut couvrir plus d'un magasin)."""

    __tablename__ = "staff_assignments"

    user_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("users.id"), primary_key=True)
    store_id: Mapped[int] = mapped_column(Integer, ForeignKey("stores.id"), primary_key=True)

    user = relationship("User", back_populates="assignments")
