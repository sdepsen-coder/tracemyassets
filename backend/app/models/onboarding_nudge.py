from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, func
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base


class OnboardingNudge(Base):
    """
    A row here means this account was sent the one-time "your first scan
    is one upload away" email (see services/onboarding_nudge.py). Kept in
    its own table because the users table cannot get new columns. The row is
    what stops a second email: there is never more than one per account.
    """

    __tablename__ = "onboarding_nudges"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"),
        primary_key=True,
    )

    sent_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
