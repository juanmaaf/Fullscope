"""The category rule table (#136): text in a bank row -> a category, in the user's order."""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from fullscope.db import Base


class CategoryRule(Base):
    __tablename__ = "category_rule"

    id: Mapped[int] = mapped_column(primary_key=True)
    position: Mapped[int]  # the first matching rule, lowest position, wins
    text: Mapped[str] = mapped_column(String(100))  # found in the label or extra text
    # Deleting a category deletes its rules; merging moves them (categories.service).
    category_id: Mapped[int] = mapped_column(
        ForeignKey("category.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
