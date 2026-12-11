"""
Periodic reconciliation of our Paddle records with Paddle's own.

Paddle tells us about subscriptions, payments and refunds through webhooks,
which are delivered at least once but can still be missed (a deploy at the
wrong moment, an outage, a bad signature secret). A missed webhook means a
paying customer without their plan or credits, or a refunded one who keeps
them. This job reads the current state from Paddle's API and repairs the
difference.

It deliberately reuses the webhook code (`apply_subscription_event`,
`record_transaction`, `apply_transaction_event`, `record_adjustment`,
`apply_adjustment_event`), so a repair is exactly what the missed webhook
would have done and every step stays idempotent:

* a subscription is applied with Paddle's own `updated_at` as its time, so a
  state we already hold that is newer is never overwritten;
* credits are keyed by transaction id, so a payment is never credited twice;
* refunds only take back credits that are still unspent.

Modes (PADDLE_RECONCILE): "off" (default, nothing runs), "report" (look,
log what differs and change nothing) and "apply" (also repair it). Run
"report" in the sandbox first.

Only IDs and counts are logged, never e-mail addresses or card data.
"""

from __future__ import annotations

import logging
from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any

import httpx
from sqlalchemy.orm import Session

from app.core.config import settings
from app.models.paddle import (
    PaddleAdjustment,
    PaddleSubscription,
    PaddleTransaction,
)
from app.models.user import User
from app.services import credits as credit_ledger
from app.services.paddle_billing import (
    PaddleApiError,
    _aware,
    api_base,
    apply_adjustment_event,
    apply_subscription_event,
    apply_transaction_event,
    record_adjustment,
    record_transaction,
)
from app.services.plan_credits import ACCESS_STATUSES

logger = logging.getLogger("tracemyassets.paddle.reconcile")

# Fixed key for the Postgres advisory lock (see scheduler.scan_round_lock), so
# two overlapping containers do not reconcile at the same time.
RECONCILE_LOCK_KEY = 7_316_041_202

PER_PAGE = 200
# Newest first, a few pages are plenty for a job that runs every few hours.
MAX_PAGES = 3
REQUEST_TIMEOUT_SECONDS = 15.0
LIVE_SUBSCRIPTION_STATUSES = "active,trialing,past_due,paused"


@dataclass
class ReconcileReport:
    apply: bool
    subscriptions_checked: int = 0
    subscriptions_differing: int = 0
    subscriptions_without_user: int = 0
    transactions_checked: int = 0
    transactions_missing: int = 0
    credits_granted_for: int = 0
    adjustments_checked: int = 0
    adjustments_differing: int = 0
    # Where we could not look or repair; the rest of the run carries on.
    errors: list[str] = field(default_factory=list)
    # IDs only, for the log.
    differing_ids: list[str] = field(default_factory=list)

    @property
    def differences(self) -> int:
        return (
            self.subscriptions_differing
            + self.transactions_missing
            + self.adjustments_differing
        )

    def summary(self) -> str:
        return (
            f"mode={'apply' if self.apply else 'report'} "
            f"subscriptions checked={self.subscriptions_checked} "
            f"differing={self.subscriptions_differing} "
            f"without_user={self.subscriptions_without_user}; "
            f"transactions checked={self.transactions_checked} "
            f"missing={self.transactions_missing} "
            f"credit_packs_credited={self.credits_granted_for}; "
            f"adjustments checked={self.adjustments_checked} "
            f"differing={self.adjustments_differing}; "
            f"errors={len(self.errors)}"
        )


# ---------------------------------------------------------------- Paddle API


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {settings.paddle_api_key}"}


def _get(url: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    try:
        response = httpx.get(
            url,
            headers=_headers(),
            params=params,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )
        response.raise_for_status()
        body = response.json()
    except (httpx.HTTPError, ValueError) as error:
        # Only the status, never the response body or the request headers.
        status = getattr(getattr(error, "response", None), "status_code", None)
        raise PaddleApiError(
            f"Paddle request failed ({type(error).__name__}, status={status})"
        ) from error

    if not isinstance(body, dict):
        raise PaddleApiError("Paddle answered with something unexpected")

    return body


def _pages(
    path: str, params: dict[str, Any], *, max_pages: int = MAX_PAGES
) -> Iterator[list[dict[str, Any]]]:
    """Pages of a Paddle list endpoint, following meta.pagination.next."""
    base = api_base()
    url = base + path
    next_params: dict[str, Any] | None = params

    for _ in range(max_pages):
        body = _get(url, next_params)
        rows = body.get("data")

        yield [row for row in rows if isinstance(row, dict)] if isinstance(
            rows, list
        ) else []

        pagination = (body.get("meta") or {}).get("pagination") or {}
        following = pagination.get("next")

        # Never follow an address that is not Paddle's own API.
        if (
            not pagination.get("has_more")
            or not isinstance(following, str)
            or not following.startswith(base + "/")
        ):
            return

        url, next_params = following, None


# ------------------------------------------------------------- subscriptions


def _subscription_state(db: Session, subscription_id: str, user_id: int | None):
    """What a subscription change would alter: row, plan and credit balance."""
    row = db.get(PaddleSubscription, subscription_id)
    user = db.get(User, user_id) if user_id else None

    return (
        None
        if row is None
        else (
            row.user_id,
            row.status,
            row.plan,
            row.interval,
            row.price_id,
            _aware(row.current_period_end),
            row.scheduled_action,
            _aware(row.scheduled_at),
        ),
        user.plan_type if user else None,
        credit_ledger.get_balance(db, user.id) if user else None,
    )


def _reconcile_subscription(
    db: Session, data: dict[str, Any], report: ReconcileReport
) -> None:
    subscription_id = str(data.get("id") or "")

    if not subscription_id:
        return

    report.subscriptions_checked += 1

    existing = db.get(PaddleSubscription, subscription_id)
    custom = data.get("custom_data")
    try:
        data_user = int(custom.get("user_id")) if isinstance(custom, dict) else None
    except (TypeError, ValueError):
        data_user = None
    user_id = existing.user_id if existing is not None else data_user

    before = _subscription_state(db, subscription_id, user_id)

    # Paddle's own updated_at is the event time: a newer state of ours wins.
    event = {
        "event_id": f"reconcile:{subscription_id}",
        "event_type": "subscription.updated",
        "occurred_at": data.get("updated_at"),
        "data": data,
    }

    savepoint = db.begin_nested()
    result = apply_subscription_event(db, event)

    if result == "ignored: unknown user":
        savepoint.rollback()
        report.subscriptions_without_user += 1
        report.differing_ids.append(subscription_id)
        logger.error(
            "Paddle subscription %s exists in Paddle but matches no user.",
            subscription_id,
        )
        return

    stored = db.get(PaddleSubscription, subscription_id)
    after = _subscription_state(
        db, subscription_id, stored.user_id if stored is not None else user_id
    )

    if before == after:
        savepoint.rollback()
        return

    report.subscriptions_differing += 1
    report.differing_ids.append(subscription_id)
    logger.warning(
        "Paddle subscription %s differs from our record (%s -> %s).",
        subscription_id,
        before[0][1:3] if before[0] else "missing",
        after[0][1:3] if after[0] else "missing",
    )

    if report.apply:
        savepoint.commit()
        db.commit()
    else:
        savepoint.rollback()


def _reconcile_subscriptions(db: Session, report: ReconcileReport) -> None:
    seen: set[str] = set()

    for page in _pages(
        "/subscriptions",
        {"status": LIVE_SUBSCRIPTION_STATUSES, "per_page": PER_PAGE},
        max_pages=10,
    ):
        for data in page:
            seen.add(str(data.get("id") or ""))
            _reconcile_subscription(db, data, report)

    # A subscription we think gives access but Paddle no longer lists as
    # live was probably canceled while a webhook was missed: ask for it.
    for row in db.query(PaddleSubscription).all():
        if row.subscription_id in seen:
            continue

        if row.status not in ACCESS_STATUSES:
            continue

        try:
            body = _get(f"{api_base()}/subscriptions/{row.subscription_id}")
        except PaddleApiError as error:
            report.errors.append(f"subscription {row.subscription_id}: {error}")
            continue

        data = body.get("data")

        if isinstance(data, dict) and data.get("id"):
            _reconcile_subscription(db, data, report)


# ------------------------------------------------- payments and adjustments


def _reconcile_transactions(db: Session, report: ReconcileReport) -> None:
    for page in _pages(
        "/transactions",
        {"status": "completed", "per_page": PER_PAGE, "order_by": "id[DESC]"},
    ):
        all_known = True

        for data in page:
            transaction_id = str(data.get("id") or "")

            if not transaction_id:
                continue

            report.transactions_checked += 1

            if db.get(PaddleTransaction, transaction_id) is not None:
                continue

            all_known = False
            report.transactions_missing += 1
            report.differing_ids.append(transaction_id)
            logger.warning(
                "Paddle transaction %s is not in our records.", transaction_id
            )

            savepoint = db.begin_nested()
            record_transaction(db, data)
            outcome = apply_transaction_event(db, {"data": data})

            if outcome.startswith("applied"):
                report.credits_granted_for += 1

            if report.apply:
                savepoint.commit()
                db.commit()
            else:
                savepoint.rollback()

        # Newest first: a page we already know entirely means nothing older
        # can be missing either.
        if all_known:
            return


def _reconcile_adjustments(db: Session, report: ReconcileReport) -> None:
    for page in _pages(
        "/adjustments",
        {"status": "approved", "per_page": PER_PAGE, "order_by": "id[DESC]"},
    ):
        all_known = True

        for data in page:
            adjustment_id = str(data.get("id") or "")

            if not adjustment_id:
                continue

            report.adjustments_checked += 1
            known = db.get(PaddleAdjustment, adjustment_id)

            if known is not None and known.status == data.get("status"):
                continue

            all_known = False
            report.adjustments_differing += 1
            report.differing_ids.append(adjustment_id)
            logger.warning(
                "Paddle adjustment %s is not in our records.", adjustment_id
            )

            savepoint = db.begin_nested()
            record_adjustment(db, data)
            apply_adjustment_event(db, {"data": data})

            if report.apply:
                savepoint.commit()
                db.commit()
            else:
                savepoint.rollback()

        if all_known:
            return


# ---------------------------------------------------------------- entry point


def reconcile(db: Session, *, apply: bool = False) -> ReconcileReport:
    """
    Compare our records with Paddle's and, with apply=True, repair them.
    Each part is isolated: a failure in one (a rejected query, a timeout) is
    reported and the others still run. Never raises for a Paddle problem.
    """
    report = ReconcileReport(apply=apply)

    if not settings.paddle_api_key:
        report.errors.append("PADDLE_API_KEY is not set")
        logger.warning("Paddle reconciliation skipped: no API key.")
        return report

    for name, step in (
        ("subscriptions", _reconcile_subscriptions),
        # Payments before refunds: a refund needs its payment recorded.
        ("transactions", _reconcile_transactions),
        ("adjustments", _reconcile_adjustments),
    ):
        try:
            step(db, report)
        except PaddleApiError as error:
            db.rollback()
            report.errors.append(f"{name}: {error}")
            logger.warning("Paddle reconciliation (%s) stopped: %s", name, error)
        except Exception:
            db.rollback()
            report.errors.append(f"{name}: unexpected error")
            logger.exception("Paddle reconciliation (%s) failed.", name)

    log = logger.warning if report.differences or report.errors else logger.info
    log("Paddle reconciliation: %s", report.summary())

    return report
