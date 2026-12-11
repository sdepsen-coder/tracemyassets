from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field


class AssetRead(BaseModel):
    id: int
    user_id: int
    title: str
    original_url: str
    thumbnail_url: str
    watermarked_url: str | None = None
    phash_value: str | None
    status: Literal["active", "archived"]
    created_at: datetime


class AssetArchiveUpdate(BaseModel):
    archived: bool


class AssetStats(BaseModel):
    total: int
    active: int
    archived: int
    monitored: int


class WatermarkPayloadRead(BaseModel):
    asset_id: int
    user_id: int
    timestamp: int
    nonce: str


class PHashComparisonRead(BaseModel):
    reference_hash: str
    candidate_hash: str
    hamming_distance: int
    similarity_percent: float


class OrbComparisonRead(BaseModel):
    reference_keypoints: int
    candidate_keypoints: int
    good_matches: int
    homography_inliers: int
    inlier_ratio_percent: float | None


class CandidateVerificationRead(BaseModel):
    asset_id: int
    watermark_verified: bool
    watermark_matches_reference: bool
    watermark_payload: WatermarkPayloadRead | None
    phash: PHashComparisonRead
    orb: OrbComparisonRead
    overall_signal: Literal[
        "WATERMARK_VERIFIED",
        "STRONG_VISUAL_MATCH",
        "POSSIBLE_VISUAL_MATCH",
        "WEAK_VISUAL_SIGNAL",
        "NO_STRONG_VISUAL_MATCH",
    ]
    review_recommended: bool

class MonitoringPreferenceRead(BaseModel):
    id: int
    asset_id: int
    enabled: bool
    alert_threshold_percent: float
    scan_frequency: Literal["daily", "weekly", "monthly"]
    last_scan_at: datetime | None
    created_at: datetime
    updated_at: datetime


class MonitoringPreferenceUpdate(BaseModel):
    enabled: bool
    alert_threshold_percent: float = Field(ge=1.0, le=100.0)
    scan_frequency: Literal["daily", "weekly", "monthly"]

class ScanJobRead(BaseModel):
    id: int
    asset_id: int
    provider: str
    status: Literal[
        "queued",
        "running",
        "completed",
        "failed",
        "cancelled",
    ]
    started_at: datetime | None
    completed_at: datetime | None
    candidate_count: int
    match_count: int
    error_message: str | None
    created_at: datetime
    updated_at: datetime


class MatchRecordRead(BaseModel):
    id: int
    asset_id: int
    scan_job_id: int | None
    source_name: str | None
    source_url: str | None
    candidate_image_url: str | None
    candidate_page_url: str | None
    candidate_image_hash: str | None
    similarity_percent: float
    watermark_verified: bool
    watermark_matches_reference: bool
    overall_signal: Literal[
        "WATERMARK_VERIFIED",
        "STRONG_VISUAL_MATCH",
        "POSSIBLE_VISUAL_MATCH",
        "WEAK_VISUAL_SIGNAL",
        "NO_STRONG_VISUAL_MATCH",
    ]
    review_status: Literal[
        "new",
        "reviewing",
        "confirmed",
        "dismissed",
        "archived",
    ]
    found_at: datetime
    reviewed_at: datetime | None
    dismissed_at: datetime | None
    notes: str | None
    source_locked: bool
    # What kind of page this was found on (derived from its address,
    # shown even when the address itself is locked) -- see
    # app.services.page_kind.
    page_kind: Literal["item", "collection", "page", "image_only"] = "page"
    # True when the scan that last recorded this match was a deep scan
    # (Google Lens), so the page can say where the extra finds came from.
    found_by_deep_scan: bool = False
    # This user's own verdict on the match ("useful", "irrelevant",
    # "unrelated" or "different"), if they gave one -- see
    # app.models.feedback.
    feedback_verdict: Literal[
        "useful",
        "irrelevant",
        "unrelated",
        "different",
    ] | None = None
    created_at: datetime
    updated_at: datetime


class MatchSummary(BaseModel):
    new: int = 0
    reviewing: int = 0
    confirmed: int = 0
    dismissed: int = 0
    archived: int = 0


class ScanDiagnosticsRead(BaseModel):
    """Counts explaining what happened to each candidate in a scan."""

    candidates: int
    no_image_address: int
    image_unreachable: int
    not_comparable: int
    below_threshold: int
    page_gone: int
    page_unrelated: int
    page_unreadable: int = 0
    recorded: int
    best_similarity_percent: float | None = None
    providers_asked: int = 0
    provider_failures: int = 0


class SimilarImageRead(BaseModel):
    """
    An image that looks close to the artwork but is NOT a confirmed copy.
    Shown for the user to check; never a match record. Where it was found
    follows the same plan rule as a match: hidden when source_locked.
    """

    source_name: str | None
    source_url: str | None
    candidate_image_url: str | None
    candidate_page_url: str | None
    similarity_percent: float
    source_locked: bool


class AssetScanRead(BaseModel):
    asset_id: int
    provider: str
    threshold_percent: float
    scan_job: ScanJobRead
    matches: list[MatchRecordRead]
    diagnostics: ScanDiagnosticsRead | None = None
    # At most 5, only when no copy was confirmed. Not stored, not matches.
    similar_images: list[SimilarImageRead] = []
    # Deep scans only: what the scan cost and what is left. credit_refunded
    # is true when no search could be made and the credit was given back.
    credits_remaining: int | None = None
    credit_refunded: bool = False

class DeepScanQueued(BaseModel):
    """Answer to a Deep scan that was put in the background queue."""

    queued: Literal[True] = True
    task_id: int
    status: Literal["queued", "running"]
    credits_remaining: int | None = None


class DeepScanTaskRead(BaseModel):
    task_id: int
    status: Literal["queued", "running", "done", "failed"]
    # Where it stands in the line (1 = next or running), while it waits.
    position: int | None = None
    # Set when done.
    result: AssetScanRead | None = None
    # Set when failed; the credit is always returned for a failed task.
    error: str | None = None
    credit_refunded: bool = False
    credits_remaining: int | None = None


class MatchRecordUpdate(BaseModel):
    review_status: Literal[
        "reviewing",
        "confirmed",
        "dismissed",
        "archived",
    ]
    notes: str | None = Field(default=None, max_length=5000)