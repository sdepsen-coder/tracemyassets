from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class DeepScanTask(Base):
    """
    A Deep scan waiting for, or going through, the background worker (see
    services/deep_scan_queue.py). Created after the credit was taken; the
    worker runs the search, and the browser polls for the result.

    A table of its own because the schema is created with create_all(),
    which adds tables but never columns to one that already exists. It has
    no foreign keys on purpose: deleting an artwork or an account must never
    be blocked by it (delete_asset removes its tasks, and finished ones are
    purged after a while).
    """

    __tablename__ = "deep_scan_tasks"

    id: Mapped[int] = mapped_column(primary_key=True, index=True)

    user_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)
    asset_id: Mapped[int] = mapped_column(Integer, index=True, nullable=False)

    # queued, running, done or failed.
    status: Mapped[str] = mapped_column(
        String(10), nullable=False, default="queued", index=True
    )

    # The credit_entries row that paid for it (refunded if it could not run).
    charge_id: Mapped[int] = mapped_column(Integer, nullable=False)
    credit_refunded: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )

    scan_job_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # JSON: the ids of the matches and the similar images this scan found.
    result_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    started_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    finished_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
