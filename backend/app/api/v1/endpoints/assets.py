import dataclasses
import json
import logging
import shutil
from dataclasses import asdict
from types import SimpleNamespace
from typing import Literal

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse, JSONResponse
from PIL import Image
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, get_db
from app.core.config import settings
from app.core.plan_limits import get_plan_limits
from app.crud.asset import (
    create_asset,
    delete_asset,
    get_asset,
    get_asset_stats,
    get_assets,
    set_asset_archived,
)
from app.crud.monitoring import (
    count_enabled_monitoring_for_user,
    get_or_create_monitoring_preference,
    update_monitoring_preference,
)
from app.crud.scan_job import mark_scan_job_failed
from app.models.asset import Asset
from app.models.deep_scan_task import DeepScanTask
from app.models.match_record import MatchRecord
from app.models.scan_diagnostic import ScanDiagnostic
from app.models.scan_job import ScanJob
from app.models.user import User
from app.schemas.asset import (
    AssetArchiveUpdate,
    AssetRead,
    AssetStats,
    CandidateVerificationRead,
    MonitoringPreferenceRead,
    MonitoringPreferenceUpdate,
    OrbComparisonRead,
    PHashComparisonRead,
    WatermarkPayloadRead,
    AssetScanRead,
    MatchRecordRead,
    DeepScanQueued,
    DeepScanTaskRead,
    ScanDiagnosticsRead,
    ScanJobRead,
)
from app.services import deep_scan_queue
from app.services.scan_runner import run_scan_for_asset
from app.services.match_presentation import (
    build_match_record_response,
    build_similar_image_response,
    is_deep_scan_provider,
)
from app.services.scheduler import last_completed_scan_at
from app.services.asset_paths import (
    asset_storage_directory,
    load_watermark_secret,
    original_file_path,
)
from app.services.credits import (
    InsufficientCredits,
    charge_for_deep_scan,
    get_balance,
    refund_charge,
)
from app.services import email_verification, user_events
from app.services.provider_budget import get_budget_status
from app.services.scan_quota import get_manual_scan_usage
from app.services.visual_search_provider import (
    get_configured_providers,
    get_deep_scan_providers,
)
from app.services.asset_ingestion import (
    DEFAULT_STORAGE_ROOT,
    MAX_UPLOAD_BYTES,
    StoredImage,
    UploadValidationError,
    ingest_image,
)
from app.services.visual_verification import (
    read_candidate_bytes,
    verify_candidate_image,
)
from app.services.watermark import WatermarkError, embed_watermark
from app.services.watermark_metadata import (
    save_verified_watermarked_png,
)


router = APIRouter(prefix="/assets", tags=["assets"])

logger = logging.getLogger("tracemyassets.assets")


PRIVATE_FILE_HEADERS = {
    "Cache-Control": "private, no-store",
    "X-Content-Type-Options": "nosniff",
}


def asset_response(asset: Asset) -> AssetRead:
    base_url = f"/api/v1/assets/{asset.id}"

    return AssetRead(
        id=asset.id,
        user_id=asset.user_id,
        title=asset.title,
        original_url=f"{base_url}/download",
        thumbnail_url=f"{base_url}/thumbnail",
        watermarked_url=(
            f"{base_url}/download-watermarked"
            if asset.watermarked_url
            else None
        ),
        phash_value=asset.phash_value,
        status=asset.status,
        created_at=asset.created_at,
    )


def require_owned_asset(
    db: Session,
    asset_id: int,
    user_id: int,
) -> Asset:
    asset = get_asset(db, asset_id, user_id)

    if asset is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Asset not found.",
        )

    return asset


def verification_response(
    *,
    asset_id: int,
    result,
) -> CandidateVerificationRead:
    payload = result.watermark_payload

    return CandidateVerificationRead(
        asset_id=asset_id,
        watermark_verified=result.watermark_matches_reference,
        watermark_matches_reference=result.watermark_matches_reference,
        watermark_payload=(
            WatermarkPayloadRead(
                asset_id=payload.asset_id,
                user_id=payload.user_id,
                timestamp=payload.timestamp,
                nonce=payload.nonce,
            )
            if payload is not None
            else None
        ),
        phash=PHashComparisonRead(
            reference_hash=result.reference_phash,
            candidate_hash=result.candidate_phash,
            hamming_distance=result.phash_hamming_distance,
            similarity_percent=result.phash_similarity_percent,
        ),
        orb=OrbComparisonRead(
            reference_keypoints=result.orb.reference_keypoints,
            candidate_keypoints=result.orb.candidate_keypoints,
            good_matches=result.orb.good_matches,
            homography_inliers=result.orb.homography_inliers,
            inlier_ratio_percent=result.orb.inlier_ratio_percent,
        ),
        overall_signal=result.overall_signal,
        review_recommended=result.review_recommended,
    )


def monitoring_response(db: Session, preference) -> MonitoringPreferenceRead:
    return MonitoringPreferenceRead(
        id=preference.id,
        asset_id=preference.asset_id,
        enabled=preference.enabled,
        alert_threshold_percent=preference.alert_threshold_percent,
        scan_frequency=preference.scan_frequency,
        last_scan_at=last_completed_scan_at(db, preference.asset_id),
        created_at=preference.created_at,
        updated_at=preference.updated_at,
    )
def scan_job_response(scan_job) -> ScanJobRead:
    return ScanJobRead(
        id=scan_job.id,
        asset_id=scan_job.asset_id,
        provider=scan_job.provider,
        status=scan_job.status,
        started_at=scan_job.started_at,
        completed_at=scan_job.completed_at,
        candidate_count=scan_job.candidate_count,
        match_count=scan_job.match_count,
        error_message=scan_job.error_message,
        created_at=scan_job.created_at,
        updated_at=scan_job.updated_at,
    )


@router.get("/stats", response_model=AssetStats)
def read_asset_stats(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, int]:
    return get_asset_stats(db, user_id=user.id)


@router.get("", response_model=list[AssetRead])
def list_assets(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=100, ge=1, le=100),
    status_filter: Literal["active", "archived", "all"] = Query(
        default="active", alias="status"
    ),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    assets = get_assets(
        db,
        user_id=user.id,
        skip=skip,
        limit=limit,
        status=None if status_filter == "all" else status_filter,
    )

    return [asset_response(asset) for asset in assets]


@router.patch("/{asset_id}/archive", response_model=AssetRead)
def update_asset_archived(
    asset_id: int,
    request: AssetArchiveUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset = require_owned_asset(
        db,
        asset_id=asset_id,
        user_id=user.id,
    )

    asset = set_asset_archived(db, asset=asset, archived=request.archived)

    db.commit()

    return asset_response(asset)


@router.delete(
    "/{asset_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_asset_permanently(
    asset_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Permanently delete an artwork, active or archived: its match
    records, scan jobs, monitoring preference, database row, and
    on-disk files.

    Not gated on archive status -- archiving is a separate, reversible
    "pause" action, unrelated to this permanent one. The client-side
    confirm step is the only safety net against an accidental delete,
    deliberately kept to one click of friction rather than forcing an
    archive-then-delete sequence a user has to discover first.
    """
    asset = require_owned_asset(
        db,
        asset_id=asset_id,
        user_id=user.id,
    )

    # Resolved before the row is deleted, since it is derived from
    # asset.original_url.
    storage_directory = asset_storage_directory(asset)

    delete_asset(db, asset=asset)
    db.commit()

    # Best-effort: the database is already the source of truth once
    # committed, so a filesystem cleanup failure should not surface
    # as an error to the user (the files may already be gone, e.g.
    # lost to a redeploy before the persistent volume was mounted).
    shutil.rmtree(storage_directory, ignore_errors=True)


@router.post(
    "",
    response_model=AssetRead,
    status_code=status.HTTP_201_CREATED,
)
def upload_asset(
    request: Request,
    title: str = Form(min_length=1, max_length=255),
    file: UploadFile = File(),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    stored: StoredImage | None = None

    try:
        clean_title = title.strip()

        if not clean_title:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail="Title must not be blank.",
            )

        if file.size is not None and file.size > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="File size must not exceed 25 MiB.",
            )

        file.file.seek(0)
        stored = ingest_image(file.file)

        original_reference = (
            f"{stored.storage_key}/{stored.original_path.name}"
        )

        # create_asset() flushes to obtain the ID, but does not commit.
        asset = create_asset(
            db,
            user_id=user.id,
            title=clean_title,
            original_reference=original_reference,
            phash_value=stored.phash_value,
        )

        secret = load_watermark_secret()
        watermarked_path = (
            stored.original_path.parent / "watermarked.png"
        )

        with Image.open(stored.original_path) as original_img:
            result = embed_watermark(
                original_img,
                asset_id=asset.id,
                user_id=user.id,
                secret=secret,
            )

            try:
                # Save metadata and verify the actual saved PNG.
                save_verified_watermarked_png(
                    result,
                    watermarked_path,
                    secret=secret,
                    original_phash=stored.phash_value,
                )

                # Store a private storage reference, not the API URL.
                asset.watermarked_url = (
                    f"{stored.storage_key}/watermarked.png"
                )

                asset.watermark_payload = json.dumps(
                    asdict(result.payload),
                    ensure_ascii=False,
                )
            finally:
                result.image.close()

        response = asset_response(asset)
        db.commit()

        user_events.record_event(
            db,
            request,
            user_events.ASSET_UPLOADED,
            user_id=user.id,
            email=user.email,
            detail=f"asset {response.id}",
        )

        return response

    except (UploadValidationError, WatermarkError) as exc:
        db.rollback()

        if stored is not None:
            shutil.rmtree(
                stored.original_path.parent,
                ignore_errors=True,
            )

        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc

    except Exception:
        db.rollback()

        if stored is not None:
            shutil.rmtree(
                stored.original_path.parent,
                ignore_errors=True,
            )

        raise

    finally:
        file.file.close()


@router.post(
    "/{asset_id}/verify-candidate",
    response_model=CandidateVerificationRead,
)
def verify_candidate(
    asset_id: int,
    candidate: UploadFile = File(),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Compare a temporary candidate upload with one owned registered artwork.

    The candidate file is processed in memory only and is not added to
    permanent asset storage.
    """
    try:
        asset = require_owned_asset(
            db,
            asset_id=asset_id,
            user_id=user.id,
        )

        if candidate.size is not None and candidate.size > MAX_UPLOAD_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail="Candidate image size must not exceed 25 MiB.",
            )

        candidate.file.seek(0)
        candidate_content = read_candidate_bytes(candidate.file)

        result = verify_candidate_image(
            reference_path=original_file_path(asset),
            reference_phash=asset.phash_value,
            expected_asset_id=asset.id,
            expected_user_id=user.id,
            candidate_content=candidate_content,
            watermark_secret=load_watermark_secret(),
        )

        return verification_response(
            asset_id=asset.id,
            result=result,
        )

    except UploadValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    except WatermarkError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail=str(exc),
        ) from exc
    finally:
        candidate.file.close()


def _execute_scan(
    db: Session,
    *,
    asset: Asset,
    user: User,
    preference,
    providers,
) -> AssetScanRead:
    """
    Run one scan with the given providers and build the response. Shared
    by the ordinary scan and the deep scan: only the providers differ.
    """
    reference_path = original_file_path(asset)
    watermarked_path = (
        reference_path.parent / "watermarked.png"
        if asset.watermarked_url
        else None
    )

    scan_job = None

    try:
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
        scan_job = outcome.scan_job

        response = AssetScanRead(
            asset_id=asset.id,
            provider=outcome.provider_name,
            threshold_percent=preference.alert_threshold_percent,
            scan_job=scan_job_response(outcome.scan_job),
            matches=[
                build_match_record_response(
                    match_record,
                    plan_type=user.plan_type,
                    found_by_deep_scan=is_deep_scan_provider(
                        outcome.provider_name
                    ),
                )
                for match_record in outcome.matches
            ],
            diagnostics=ScanDiagnosticsRead(
                **dataclasses.asdict(outcome.diagnostics)
            ),
            similar_images=[
                build_similar_image_response(
                    similar, plan_type=user.plan_type
                )
                for similar in (outcome.similar_images or [])
            ],
        )

        db.commit()

        return response

    except Exception as exc:
        db.rollback()

        if scan_job is not None:
            # Recreate a short-lived transaction to persist the failed
            # status.
            try:
                failed_job = db.merge(scan_job)
                mark_scan_job_failed(
                    db,
                    failed_job,
                    error_message=str(exc),
                )
                db.commit()
            except Exception:
                db.rollback()

        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The scan could not be completed.",
        ) from exc


@router.post(
    "/{asset_id}/scan",
    response_model=AssetScanRead,
)
def scan_asset(
    asset_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Run a monitoring scan for one owned artwork.

    The discovery provider(s) are selected by VISUAL_SEARCH_PROVIDER
    (see app.core.config) -- a single name, or several comma-separated
    names run together per scan (e.g.
    "google-vision,rainforest-amazon,etsy"). Defaults to a fake/demo
    provider that does not scan the public web. Whichever provider(s)
    are configured, every discovered candidate is still re-verified
    through our own pHash/watermark/ORB pipeline before becoming a
    match record -- see get_configured_providers() and
    verify_candidate_image().
    """
    asset = require_owned_asset(
        db,
        asset_id=asset_id,
        user_id=user.id,
    )

    usage = get_manual_scan_usage(db, user)

    if usage.exhausted:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"You have used your {usage.limit} Standard scans for this "
                f"month. They reset on {usage.resets_on:%d %B}. Scheduled "
                "scans keep running, and a Deep scan uses its own credits."
            ),
        )

    preference = get_or_create_monitoring_preference(
        db,
        asset_id=asset.id,
    )

    try:
        providers = get_configured_providers()
    except RuntimeError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    response = _execute_scan(
        db,
        asset=asset,
        user=user,
        preference=preference,
        providers=providers,
    )

    user_events.record_event(
        db,
        request,
        user_events.SCAN,
        user_id=user.id,
        email=user.email,
        detail=f"asset {asset_id}",
    )

    return response

@router.post(
    "/{asset_id}/deep-scan",
    response_model=AssetScanRead,
)
def deep_scan_asset(
    asset_id: int,
    request: Request,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Run a deep scan for one owned artwork: Google Lens exact matches
    through SerpApi, on top of what the ordinary scans already cover.

    It costs real money per search, so it is gated three ways before any
    search is made: the plan must allow it, the provider must be
    configured, and the daily / monthly allowance must have room (see
    app.services.provider_budget). Every candidate it finds still goes
    through our own pHash / watermark / ORB verification, exactly like an
    ordinary scan.
    """
    asset = require_owned_asset(
        db,
        asset_id=asset_id,
        user_id=user.id,
    )

    if not get_plan_limits(user.plan_type).allows_deep_scan:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Deep scan is not available on your plan yet.",
        )

    try:
        providers = get_deep_scan_providers()
    except RuntimeError as exc:
        # The reason names a setting and a provider: for the operator's
        # log, not for the user.
        logger.warning("Deep scan unavailable: %s", exc)

        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Deep scan is not available right now. Please try again later.",
        ) from exc

    budget = get_budget_status(
        db,
        "serpapi",
        daily_limit=settings.serpapi_daily_limit,
        monthly_limit=settings.serpapi_monthly_limit,
    )
    blocked = budget.blocked_period()

    if blocked is not None:
        when = "today" if blocked == "daily" else "this month"

        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                f"The deep scan allowance for {when} has been used up. "
                "Please try again later."
            ),
        )

    preference = get_or_create_monitoring_preference(
        db,
        asset_id=asset.id,
    )

    queued_mode = deep_scan_queue.queue_enabled()

    if queued_mode and deep_scan_queue.asset_has_active_task(
        db, asset_id=asset.id
    ):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A Deep scan for this artwork is already running.",
        )

    if (
        queued_mode
        and deep_scan_queue.active_task_count(db, user_id=user.id)
        >= deep_scan_queue.MAX_ACTIVE_PER_USER
    ):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=(
                "You already have several Deep scans running. "
                "Please wait for one to finish."
            ),
        )

    # Last gate: the credit. It is taken (and committed) before the search,
    # so a crash can never give a free scan, and given back below if no
    # search could be made.
    try:
        charge = charge_for_deep_scan(
            db,
            user_id=user.id,
            asset_id=asset.id,
        )
    except InsufficientCredits as exc:
        if not email_verification.is_verified(db, user.id):
            raise HTTPException(
                status_code=status.HTTP_402_PAYMENT_REQUIRED,
                detail=(
                    "Please confirm your email address to receive your "
                    "free deep scan credits. We sent you a link; you can "
                    "ask for a new one from the banner at the top."
                ),
            ) from exc

        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=(
                "You have no deep scan credits left. "
                "Contact support to get more."
            ),
        ) from exc

    if queued_mode:
        # The credit is paid; the worker runs the search (and gives the
        # credit back if it could not run). The browser polls for it.
        try:
            task = deep_scan_queue.enqueue(
                db, user_id=user.id, asset_id=asset.id, charge=charge
            )
        except Exception:
            db.rollback()
            refund_charge(db, charge, note="The scan could not be queued")
            raise

        user_events.record_event(
            db,
            request,
            user_events.DEEP_SCAN,
            user_id=user.id,
            email=user.email,
            detail=f"asset {asset_id}, queued",
        )

        return JSONResponse(
            status_code=status.HTTP_202_ACCEPTED,
            content=DeepScanQueued(
                task_id=task.id,
                status="queued",
                credits_remaining=get_balance(db, user.id),
            ).model_dump(),
        )

    try:
        response = _execute_scan(
            db,
            asset=asset,
            user=user,
            preference=preference,
            providers=providers,
        )
    except Exception:
        # The scan itself broke before it could report anything.
        refund_charge(db, charge, note="The scan failed")

        raise

    diagnostics = response.diagnostics
    refunded = False

    if (
        diagnostics is not None
        and diagnostics.providers_asked > 0
        and diagnostics.provider_failures >= diagnostics.providers_asked
    ):
        refunded = refund_charge(db, charge)

    response.credit_refunded = refunded
    response.credits_remaining = get_balance(db, user.id)

    user_events.record_event(
        db,
        request,
        user_events.DEEP_SCAN,
        user_id=user.id,
        email=user.email,
        detail=f"asset {asset_id}" + (", credit refunded" if refunded else ""),
    )

    return response


def _task_result(
    db: Session, *, task, user: User, asset: Asset
) -> AssetScanRead | None:
    """Rebuild a finished Deep scan's answer from what the worker stored."""
    scan_job = (
        db.get(ScanJob, task.scan_job_id) if task.scan_job_id else None
    )

    if scan_job is None or not task.result_json:
        return None

    stored = json.loads(task.result_json)
    preference = get_or_create_monitoring_preference(db, asset_id=asset.id)
    match_ids = [int(i) for i in stored.get("match_ids", [])]
    records = {
        record.id: record
        for record in db.scalars(
            select(MatchRecord).where(MatchRecord.id.in_(match_ids))
        )
    }
    diagnostics_row = db.scalar(
        select(ScanDiagnostic).where(ScanDiagnostic.scan_job_id == scan_job.id)
    )

    return AssetScanRead(
        asset_id=asset.id,
        provider=scan_job.provider,
        threshold_percent=preference.alert_threshold_percent,
        scan_job=scan_job_response(scan_job),
        matches=[
            build_match_record_response(
                records[match_id],
                plan_type=user.plan_type,
                found_by_deep_scan=True,
            )
            for match_id in match_ids
            if match_id in records
        ],
        diagnostics=(
            ScanDiagnosticsRead(
                **{
                    name: getattr(diagnostics_row, name)
                    for name in ScanDiagnosticsRead.model_fields
                }
            )
            if diagnostics_row is not None
            else None
        ),
        similar_images=[
            build_similar_image_response(
                SimpleNamespace(**item), plan_type=user.plan_type
            )
            for item in stored.get("similar", [])
        ],
        credit_refunded=task.credit_refunded,
        credits_remaining=get_balance(db, user.id),
    )


@router.get(
    "/{asset_id}/deep-scan/{task_id}",
    response_model=DeepScanTaskRead,
)
def read_deep_scan_task(
    asset_id: int,
    task_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Where a queued Deep scan stands, and its result once it is done."""
    asset = require_owned_asset(db, asset_id=asset_id, user_id=user.id)
    task = db.get(DeepScanTask, task_id)

    if task is None or task.user_id != user.id or task.asset_id != asset.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Deep scan not found.",
        )

    result = (
        _task_result(db, task=task, user=user, asset=asset)
        if task.status == "done"
        else None
    )

    return DeepScanTaskRead(
        task_id=task.id,
        status=task.status,
        position=(
            deep_scan_queue.queue_position(db, task)
            if task.status in deep_scan_queue.ACTIVE
            else None
        ),
        result=result,
        error=task.error_message if task.status == "failed" else None,
        credit_refunded=task.credit_refunded,
        credits_remaining=get_balance(db, user.id),
    )


@router.get(
    "/{asset_id}/monitoring",
    response_model=MonitoringPreferenceRead,
)
def read_asset_monitoring(
    asset_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset = require_owned_asset(
        db,
        asset_id=asset_id,
        user_id=user.id,
    )

    preference = get_or_create_monitoring_preference(
        db,
        asset_id=asset.id,
    )

    db.commit()

    return monitoring_response(db, preference)


@router.put(
    "/{asset_id}/monitoring",
    response_model=MonitoringPreferenceRead,
)
def update_asset_monitoring(
    asset_id: int,
    request: MonitoringPreferenceUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset = require_owned_asset(
        db,
        asset_id=asset_id,
        user_id=user.id,
    )

    limits = get_plan_limits(user.plan_type)

    if request.scan_frequency not in limits.allowed_scan_frequencies:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail=(
                f"The {user.plan_type} plan does not include "
                f"{request.scan_frequency} scans. Allowed: "
                f"{', '.join(sorted(limits.allowed_scan_frequencies))}."
            ),
        )

    if request.enabled:
        existing_preference = get_or_create_monitoring_preference(
            db,
            asset_id=asset.id,
        )

        if not existing_preference.enabled:
            enabled_count = count_enabled_monitoring_for_user(
                db,
                user_id=user.id,
                exclude_asset_id=asset.id,
            )

            if enabled_count >= limits.max_monitored_assets:
                raise HTTPException(
                    status_code=status.HTTP_403_FORBIDDEN,
                    detail=(
                        f"The {user.plan_type} plan allows monitoring "
                        f"up to {limits.max_monitored_assets} asset(s). "
                        "Disable monitoring on another asset first, or "
                        "upgrade your plan."
                    ),
                )

    preference = update_monitoring_preference(
        db,
        asset_id=asset.id,
        enabled=request.enabled,
        alert_threshold_percent=request.alert_threshold_percent,
        scan_frequency=request.scan_frequency,
    )

    db.commit()

    return monitoring_response(db, preference)


@router.get("/{asset_id}", response_model=AssetRead)
def read_asset(
    asset_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset = require_owned_asset(db, asset_id, user.id)

    return asset_response(asset)


@router.get("/{asset_id}/download")
def download_asset(
    asset_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset = require_owned_asset(db, asset_id, user.id)
    path = original_file_path(asset)

    media_types = {
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".webp": "image/webp",
    }

    return FileResponse(
        path=path,
        media_type=media_types[path.suffix],
        filename=f"asset-{asset.id}{path.suffix}",
        headers=PRIVATE_FILE_HEADERS,
    )


@router.get("/{asset_id}/thumbnail")
def download_thumbnail(
    asset_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset = require_owned_asset(db, asset_id, user.id)
    original = original_file_path(asset)
    thumbnail = (original.parent / "thumbnail.png").resolve()

    if (
        not thumbnail.is_relative_to(DEFAULT_STORAGE_ROOT.resolve())
        or not thumbnail.is_file()
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Thumbnail not found.",
        )

    return FileResponse(
        path=thumbnail,
        media_type="image/png",
        headers=PRIVATE_FILE_HEADERS,
    )


@router.get("/{asset_id}/download-watermarked")
def download_watermarked_asset(
    asset_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    asset = require_owned_asset(db, asset_id, user.id)

    if not asset.watermarked_url:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Watermarked file not found.",
        )

    root = DEFAULT_STORAGE_ROOT.resolve()
    path = (root / asset.watermarked_url).resolve()

    original = original_file_path(asset)
    expected_path = original.parent / "watermarked.png"

    if (
        not path.is_relative_to(root)
        or path != expected_path
        or not path.is_file()
    ):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Watermarked file not found.",
        )

    return FileResponse(
        path=path,
        media_type="image/png",
        filename=f"asset-{asset.id}-watermarked.png",
        headers=PRIVATE_FILE_HEADERS,
    )