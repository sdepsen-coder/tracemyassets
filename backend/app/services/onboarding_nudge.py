"""
One email for an account that signed up but never uploaded an artwork.

Why: in the first weeks, half the accounts did nothing after signing up.
The email is sent once, 24 to 72 hours after sign-up, only if the address is
confirmed and no artwork exists. It says what to do and that no reminder
will follow. Off unless ONBOARDING_NUDGE=on (see core/config.py), so nothing
is sent until the owner switches it on.

Counts only: it never mentions matches or sources.
"""

from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone
from html import escape

from sqlalchemy import exists, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.asset import Asset
from app.models.onboarding_nudge import OnboardingNudge
from app.models.user import User
from app.models.user_suspension import UserSuspension
from app.services.email_service import email_enabled, send_email
from app.services.email_verification import is_verified

logger = logging.getLogger("tracemyassets.onboarding")

# A fixed key for the Postgres advisory lock around one round (see
# scheduler.scan_round_lock).
NUDGE_LOCK_KEY = 7_316_041_203

MIN_AGE = timedelta(hours=24)
MAX_AGE = timedelta(hours=72)
MAX_PER_ROUND = 50


def build_nudge_email() -> tuple[str, str, str]:
    """Returns (subject, html, text)."""
    link = f"{settings.frontend_url}/protect"
    subject = "Your first scan is one upload away"

    text = (
        "You created a TraceMyAssets account but have not uploaded an "
        "artwork yet.\n\n"
        "Upload one image and we search the web for copies of it. The Free "
        "plan needs no card, and your original is never published.\n\n"
        f"Start your first scan: {link}\n\n"
        "This is a one-time message. We will not send reminders. If "
        "something stopped you, just reply and tell us what; it helps."
    )

    html = (
        "<div style=\"font-family:Arial,Helvetica,sans-serif;"
        "max-width:520px;line-height:1.5;color:#1a1a1a\">"
        "<p>You created a TraceMyAssets account but have not uploaded an "
        "artwork yet.</p>"
        "<p>Upload one image and we search the web for copies of it. The "
        "Free plan needs no card, and your original is never published.</p>"
        f"<p><a href=\"{escape(link, quote=True)}\">Start your first scan"
        "</a></p>"
        "<p style=\"color:#666;font-size:13px\">This is a one-time message. "
        "We will not send reminders. If something stopped you, just reply "
        "and tell us what; it helps.</p></div>"
    )

    return subject, html, text


def due_users(db: Session, *, now: datetime | None = None) -> list[User]:
    """Accounts that should get the email now (oldest first, capped)."""
    current = now or datetime.now(timezone.utc)

    users = db.scalars(
        select(User)
        .where(
            User.created_at <= current - MIN_AGE,
            User.created_at >= current - MAX_AGE,
            ~exists().where(Asset.user_id == User.id),
            ~exists().where(OnboardingNudge.user_id == User.id),
            ~exists().where(UserSuspension.user_id == User.id),
        )
        .order_by(User.created_at)
        .limit(MAX_PER_ROUND)
    )

    return [user for user in users if is_verified(db, user.id)]


def send_due_nudges(db: Session, *, now: datetime | None = None) -> int:
    """
    Send the email to every due account and remember it. Returns how many
    were sent. An account is only marked when the provider accepted the
    message, so a failed send is tried again in the next round (the 72 hour
    window limits how long).
    """
    if not email_enabled():
        return 0

    sent = 0
    subject, html, text = build_nudge_email()

    for user in due_users(db, now=now):
        if not send_email(to=user.email, subject=subject, html=html, text=text):
            continue

        db.add(OnboardingNudge(user_id=user.id))
        db.commit()
        sent += 1

    if sent:
        logger.info("Onboarding nudge sent to %s account(s).", sent)

    return sent
