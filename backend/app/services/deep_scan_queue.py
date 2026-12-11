"""
Background queue for Deep scans.

A Deep scan used to run inside the HTTP request: slow third-party pages and
the search itself could keep a request open for a minute or more, and a user
who closed the tab or lost the connection lost sight of a scan that was
already paid for. With DEEP_SCAN_QUEUE=on the request does only the quick
checks (plan, provider, allowance, credit), writes a DeepScanTask and
returns at once; the scheduler's worker runs the scan, and the browser polls
for the result.

Deliberately a table plus the existing in-process scheduler, not Celery or
Redis (see scheduler.py for why). Safe with two containers during a deploy:
a task is claimed with one conditional UPDATE, so only one worker gets it.

Credit rules are unchanged: the credit is taken before the task is queued
and given back if no search could be made, if the scan broke, or if the
worker disappeared mid-scan (see recover_stuck_tasks).
"""

from __future__ import annotations

import json
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.config import settings
from app.crud.monitoring import get_or_create_monitoring_preference
from app.crud.scan_job import mark_scan_job_failed
from app.models.asset import Asset
from app.models.credit_entry import CreditEntry
from app.models.deep_scan_task import DeepScanTask
from app.models.scan_job import ScanJob
from app.models.user import User
from app.services.asset_paths import load_watermark_secret, original_file_path
from app.services.credits import refund_charge
from app.services.scan_runner import run_scan_for_asset
from app.services.visual_search_provider import get_deep_scan_providers

logger = logging.getLogger("tracemyassets.deep_scan_queue")

ACTIVE = ("queued", "running")
MAX_ACTIVE_PER_USER = 3
KEEP_FINISHED_DAYS = 30


def queue_enabled() -> bool:
    """On only when the worker that would run the tasks is on as well."""
    return settings.deep_scan_queue_enabled and settings.scan_scheduler_enabled


def _now() -> datetime:
    return datetime.now(timezone.utc)


def active_task_count(db: Session, *, user_id: int) -> int:
    return int(
        db.scalar(
            select(func.count())
            .select_from(DeepScanTask)
            .where(
                DeepScanTask.user_id == user_id,
                DeepScanTask.status.in_(ACTIVE),
            )
        )
        or 0
    )


def asset_has_active_task(db: Session, *, asset_id: int) -> bool:
    return (
        db.scalar(
            select(DeepScanTask.id)
            .where(
                DeepScanTask.asset_id == asset_id,
                DeepScanTask.status.in_(ACTIVE),
            )
            .limit(1)
        )
        is not None
    )


def enqueue(
    db: Session, *, user_id: int, asset_id: int, charge: CreditEntry
) -> DeepScanTask:
    """Queue a paid Deep scan. Commits."""
    task = DeepScanTask(
        user_id=user_id,
        asset_id=asset_id,
        status="queued",
        charge_id=charge.id,
    )
    db.add(task)
    db.commit()
    db.refresh(task)

    return task


def queue_position(db: Session, task: DeepScanTask) -> int:
    """1 = next to run (or running); counts tasks created before this one."""
    ahead = db.scalar(
        select(func.count())
        .select_from(DeepScanTask)
        .where(
            DeepScanTask.status.in_(ACTIVE),
            DeepScanTask.id < task.id,
        )
    )

    return int(ahead or 0) + 1


def claim_next(db: Session) -> DeepScanTask | None:
    """Take the oldest queued task, or None. One winner per task."""
    candidate_id = db.scalar(
        select(DeepScanTask.id)
        .where(DeepScanTask.status == "queued")
        .order_by(DeepScanTask.id)
        .limit(1)
    )

    if candidate_id is None:
        return None

    claimed = db.execute(
        update(DeepScanTask)
        .where(
            DeepScanTask.id == candidate_id,
            DeepScanTask.status == "queued",
        )
        .values(status="running", started_at=_now())
    )
    db.commit()

    if claimed.rowcount != 1:
        return None  # another worker got it

    return db.get(DeepScanTask, candidate_id)


def _finish(
    db: Session,
    task: DeepScanTask,
    *,
    status: str,
    error: str | None = None,
    refund: bool = False,
    scan_job_id: int | None = None,
    result: dict | None = None,
) -> None:
    charge = db.get(CreditEntry, task.charge_id)

    if refund and charge is not None:
        refund_charge(db, charge, note="The Deep scan could not run")
        task.credit_refunded = True

    task.status = status
    task.error_message = error
    task.scan_job_id = scan_job_id
    task.result_json = json.dumps(result) if result is not None else None
    task.finished_at = _now()
    db.add(task)
    db.commit()


def run_task(db: Session, task: DeepScanTask) -> None:
    """Run one claimed task to the end. Never raises."""
    scan_job_id: int | None = None

    try:
        asset = db.get(Asset, task.asset_id)
        user = db.get(User, task.user_id)

        if asset is None or user is None:
            # Deleted while it waited: nothing to scan, the credit goes back.
            _finish(db, task, status="failed", error="gone", refund=True)
            return

        providers = get_deep_scan_providers()
        preference = get_or_create_monitoring_preference(db, asset_id=asset.id)
        reference_path = original_file_path(asset)
        watermarked_path = (
            reference_path.parent / "watermarked.png"
            if asset.watermarked_url
            else None
        )

        outcome = run_scan_for_asset(
            db,
            asset=asset,
            user_id=user.id,
            preference=preference,
            reference_path=reference_path,
            watermarked_path=watermarked_path,
            watermark_secret=load_watermark_secret(),
            providers=providers,
        )
        scan_job_id = outcome.scan_job.id
        diagnostics = outcome.diagnostics
        result = {
            "match_ids": [match.id for match in outcome.matches],
            "similar": [
                {
                    "source_name": s.source_name,
                    "source_url": s.source_url,
                    "candidate_image_url": s.candidate_image_url,
                    "candidate_page_url": s.candidate_page_url,
                    "candidate_image_hash": s.candidate_image_hash,
                    "similarity_percent": s.similarity_percent,
                    "orb_inliers": s.orb_inliers,
                }
                for s in (outcome.similar_images or [])
            ],
        }
        db.commit()

        _finish(
            db,
            task,
            status="done",
            # No search could be made: the credit goes back.
            refund=diagnostics.no_search_made,
            scan_job_id=scan_job_id,
            result=result,
        )
    except Exception as exc:
        db.rollback()
        logger.exception("Deep scan task %s failed.", task.id)

        try:
            if scan_job_id is not None:
                failed_job = db.get(ScanJob, scan_job_id)

                if failed_job is not None:
                    mark_scan_job_failed(
                        db, failed_job, error_message=str(exc)
                    )

            _finish(
                db,
                task,
                status="failed",
                error="The scan could not be completed.",
                refund=True,
                scan_job_id=scan_job_id,
            )
        except Exception:
            db.rollback()
            logger.exception(
                "Deep scan task %s could not even be marked failed.", task.id
            )


def recover_stuck_tasks(db: Session) -> int:
    """Fail tasks whose worker disappeared, and give the credit back."""
    cutoff = _now() - timedelta(minutes=settings.deep_scan_stuck_minutes)
    stuck = list(
        db.scalars(
            select(DeepScanTask).where(
                DeepScanTask.status == "running",
                DeepScanTask.started_at < cutoff,
            )
        )
    )

    for task in stuck:
        logger.warning("Deep scan task %s was left running; failing it.", task.id)
        _finish(
            db,
            task,
            status="failed",
            error="The scan was interrupted.",
            refund=True,
        )

    return len(stuck)


def purge_finished_tasks(db: Session) -> int:
    cutoff = _now() - timedelta(days=KEEP_FINISHED_DAYS)
    removed = db.execute(
        delete(DeepScanTask).where(
            DeepScanTask.status.in_(("done", "failed")),
            DeepScanTask.finished_at < cutoff,
        )
    )
    db.commit()

    return removed.rowcount or 0


def process_queue(db: Session, *, max_tasks: int = 3) -> int:
    """One worker tick: repair, then run up to max_tasks queued tasks."""
    recover_stuck_tasks(db)
    ran = 0

    while ran < max_tasks:
        task = claim_next(db)

        if task is None:
            break

        run_task(db, task)
        ran += 1

    return ran
