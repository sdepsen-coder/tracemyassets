from app.db.session import engine
from app.models.base import Base


def initialize_database() -> None:
    from app.models import (  # noqa: F401
        asset,
        credit_entry,
        deep_scan_task,
        deleted_signup,
        email_verification,
        feedback,
        match,
        match_record,
        monitoring,
        onboarding_nudge,
        paddle,
        password_reset,
        provider_usage,
        scan_diagnostic,
        scan_job,
        session_cutoff,
        signup_attribution,
        signup_key,
        takedown,
        user,
        user_event,
        user_suspension,
    )

    Base.metadata.create_all(bind=engine)