
from datetime import datetime, timezone

from sqlalchemy import (
    DateTime,
    ForeignKey,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.catalog import Base
from app.models.account import User


class CustomerPreference(Base):
    __tablename__ = "customer_preferences"

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "preference_key",
            name="uq_customer_preference_user_key",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    preference_key: Mapped[str] = mapped_column(
        String(100), nullable=False
    )

    preference_value: Mapped[str] = mapped_column(
        String(255), nullable=False
    )

    source: Mapped[str] = mapped_column(
        String(20), nullable=False, default="explicit"
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    user: Mapped[User] = relationship()
