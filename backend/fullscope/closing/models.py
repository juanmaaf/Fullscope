"""The closed date: one row at most, none when nothing has been closed (#139)."""

from datetime import date

from sqlalchemy.orm import Mapped, mapped_column

from fullscope.db import Base


class MonthClose(Base):
    __tablename__ = "month_close"

    id: Mapped[int] = mapped_column(primary_key=True)  # always 1
    closed_through: Mapped[date | None]  # a month's last day; None: everything open
