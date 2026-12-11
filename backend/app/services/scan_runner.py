"""
Core scan-execution logic, shared by the HTTP /scan endpoint
(app.api.v1.endpoints.assets) and the background scheduler
(app.services.scheduler). Contains no FastAPI-specific code, so it can
run outside a request context (e.g. from a scheduled job with its own
plain DB session).
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path

from sqlalchemy.orm import Session

from app.crud.match_record import (
    find_existing_match_for_dedup,
    record_or_touch_match,
)
from app.crud.scan_diagnostic import record_scan_diagnostics
from app.crud.scan_job import (
    create_scan_job,
    mark_scan_job_completed,
    mark_scan_job_running,
)
from app.models.asset import Asset
from app.models.match_record import MatchRecord
from app.models.monitoring import MonitoringPreference
from app.models.scan_job import ScanJob
from app.services.asset_ingestion import UploadValidationError
from app.services.visual_search_provider import (
    DiscoveredCandidate,
    VisualSearchProvider,
    fetch_candidate_bytes,
    get_configured_providers,
)
from app.services.page_images import read_page_images
from app.services.page_check import (
    PageStatus,
    check_candidate_page,
    should_show_match,
)
from app.services.visual_verification import (
    is_geometric_copy,
    verify_candidate_image,
)
from app.services.watermark import WatermarkError

logger = logging.getLogger("tracemyassets.scan_runner")


@dataclass
class ScanDiagnostics:
    """
    Why a scan's candidates did or did not become matches.

    Only counts (plus the best similarity seen) -- never source URLs,
    because those are hidden from Free-plan users. The URLs and
    per-candidate reasons go to the server log instead.
    """

    candidates: int = 0
    no_image_address: int = 0
    image_unreachable: int = 0
    not_comparable: int = 0
    below_threshold: int = 0
    page_gone: int = 0
    page_unrelated: int = 0
    page_unreadable: int = 0
    recorded: int = 0
    best_similarity_percent: float | None = None
    # How many discovery providers were asked, and how many of those
    # failed to search at all (a timeout, an API error, a spent budget).
    # When every one failed, no search was made -- see
    # ScanDiagnostics.no_search_made.
    providers_asked: int = 0
    provider_failures: int = 0

    @property
    def no_search_made(self) -> bool:
        return (
            self.providers_asked > 0
            and self.provider_failures >= self.providers_asked
        )


# "Similar images": candidates that are not confirmed copies but look close
# enough that the user may want to check them. They are shown only when the
# scan confirmed no copy, are never recorded as matches, never trigger an
# email, and cost no extra paid search. A whole-image hash of unrelated
# pictures sits around 50 percent (65 percent is out of reach by chance for
# all but about 1 in 150 pairs); unrelated pictures give at most about 4
# consistent ORB points, so 10 is clearly above noise.
MAX_SIMILAR_IMAGES = 5
SIMILAR_MIN_PHASH_PERCENT = 65.0
SIMILAR_MIN_ORB_INLIERS = 10


@dataclass(frozen=True)
class SimilarImage:
    source_name: str
    source_url: str | None
    candidate_image_url: str | None
    candidate_page_url: str | None
    candidate_image_hash: str
    similarity_percent: float
    orb_inliers: int


def is_reasonably_similar(
    phash_similarity_percent: float, orb_inliers: int
) -> bool:
    return (
        phash_similarity_percent >= SIMILAR_MIN_PHASH_PERCENT
        or orb_inliers >= SIMILAR_MIN_ORB_INLIERS
    )


def pick_similar_images(pool: list[SimilarImage]) -> list[SimilarImage]:
    """The closest few, without repeats and never padded to a number."""
    chosen: list[SimilarImage] = []
    seen_urls: set[str] = set()
    seen_hashes: set[str] = set()

    for item in sorted(
        pool,
        key=lambda i: (i.similarity_percent, i.orb_inliers),
        reverse=True,
    ):
        if (
            item.candidate_image_url in seen_urls
            or item.candidate_image_hash in seen_hashes
        ):
            continue

        if item.candidate_image_url:
            seen_urls.add(item.candidate_image_url)

        seen_hashes.add(item.candidate_image_hash)
        chosen.append(item)

        if len(chosen) >= MAX_SIMILAR_IMAGES:
            break

    return chosen


@dataclass
class ScanOutcome:
    scan_job: ScanJob
    matches: list[MatchRecord]
    provider_name: str
    diagnostics: ScanDiagnostics
    # Close-looking images for the user to check; filled only when the
    # scan confirmed no copy. Not matches, not stored.
    similar_images: list[SimilarImage] | None = None
    # Matches this scan recorded for the first time (a re-discovery of a
    # match from an earlier scan does not count as new).
    new_match_count: int = 0


def _collect_candidates(
    providers: list[VisualSearchProvider],
    *,
    asset_id: int,
    asset_title: str,
    reference_path: Path,
    watermarked_path: Path | None,
    failed: list[str] | None = None,
) -> list[DiscoveredCandidate]:
    """
    Run every configured provider and pool their candidates. The names
    of providers that failed are appended to `failed`, if given.

    One provider failing at *search* time (a timeout, a rate limit, an
    API error for this particular query) must not lose the candidates
    the other providers already found -- so each provider's
    find_candidates() is isolated here, the same way the scheduler
    isolates failures per asset. A provider that fails to even
    *construct* (a missing/invalid API key) still fails fast, before
    this point -- see get_configured_providers() /
    visual_search_provider._build_provider().
    """
    candidates: list[DiscoveredCandidate] = []

    for provider in providers:
        try:
            candidates.extend(
                provider.find_candidates(
                    asset_id=asset_id,
                    asset_title=asset_title,
                    reference_original_path=reference_path,
                    reference_watermarked_path=watermarked_path,
                )
            )
        except Exception:
            logger.exception(
                "Discovery provider %r failed for asset_id=%s -- "
                "continuing with the remaining provider(s).",
                provider.name,
                asset_id,
            )

            if failed is not None:
                failed.append(provider.name)

    return candidates


# Search engines sometimes report a page that contains a matching image
# without saying which image. We read a few such pages ourselves and check
# their main images. Bounded so a scan (which runs inside an HTTP request)
# cannot be held up by slow third-party sites.
MAX_PAGES_TO_READ = 6

# Signals that already carry evidence beyond the perceptual hash.
HASH_ONLY_EXEMPT_SIGNALS = frozenset(
    {"WATERMARK_VERIFIED", "STRONG_VISUAL_MATCH"}
)
PAGE_READING_BUDGET_SECONDS = 45.0


class PageReadBudget:
    """
    Shared limit on how many pages one scan may read itself, whether to
    find images on image-less results or to confirm a doubtful page.
    """

    def __init__(
        self,
        max_pages: int | None = None,
        seconds: float | None = None,
    ) -> None:
        self.remaining = (
            MAX_PAGES_TO_READ if max_pages is None else max_pages
        )
        self.deadline = time.monotonic() + (
            PAGE_READING_BUDGET_SECONDS if seconds is None else seconds
        )

    def take(self) -> bool:
        if self.remaining <= 0 or time.monotonic() > self.deadline:
            return False

        self.remaining -= 1
        return True


class PageVerdict(Enum):
    SHOWS = "shows"      # one of the page's images is our artwork
    ABSENT = "absent"    # the page was read and none of its images is
    UNKNOWN = "unknown"  # could not be read or compared: no verdict


def _page_verdict(
    page_url: str,
    *,
    reference_path: Path,
    asset: Asset,
    user_id: int,
    watermark_secret: bytes,
    threshold_percent: float,
    budget: PageReadBudget,
    strict: bool = False,
) -> PageVerdict:
    """
    Read the page's own main images and compare them with the artwork.

    Normally a whole-image similarity at the user's threshold is enough.
    With strict=True only a watermark or geometric evidence counts: used
    when the match so far rests on a perceptual hash alone, which small
    previews of look-alike pictures can fool.

    ABSENT is only returned when at least one image on the page could be
    compared and none was our artwork, so a blocked or unreadable page
    never counts against a match.
    """
    if not budget.take():
        return PageVerdict.UNKNOWN

    failure, image_urls = read_page_images(page_url)

    if failure is not None or not image_urls:
        return PageVerdict.UNKNOWN

    compared = 0

    for image_url in image_urls:
        content = fetch_candidate_bytes(image_url)

        if content is None:
            continue

        try:
            result = verify_candidate_image(
                reference_path=reference_path,
                reference_phash=asset.phash_value,
                expected_asset_id=asset.id,
                expected_user_id=user_id,
                candidate_content=content,
                watermark_secret=watermark_secret,
            )
        except (UploadValidationError, WatermarkError):
            continue

        compared += 1

        if (
            result.watermark_matches_reference
            or (
                not strict
                and result.phash_similarity_percent >= threshold_percent
            )
            or is_geometric_copy(
                result.orb.homography_inliers,
                result.orb.inlier_ratio_percent,
            )
        ):
            return PageVerdict.SHOWS

    return PageVerdict.ABSENT if compared else PageVerdict.UNKNOWN


def _page_shows_reference(
    page_url: str,
    *,
    reference_path: Path,
    asset: Asset,
    user_id: int,
    watermark_secret: bytes,
    threshold_percent: float,
    budget: PageReadBudget,
) -> bool:
    """
    Content-based confirmation for a page whose HTML does not mention
    the matched image address: read the page's own main images and keep
    the page only if one of them is really our artwork. Unrelated pages
    (search results, catalogue back-ends) show nothing that matches.
    """
    return (
        _page_verdict(
            page_url,
            reference_path=reference_path,
            asset=asset,
            user_id=user_id,
            watermark_secret=watermark_secret,
            threshold_percent=threshold_percent,
            budget=budget,
        )
        is PageVerdict.SHOWS
    )


def _expand_pages_without_images(
    candidates: list[DiscoveredCandidate],
    diagnostics: "ScanDiagnostics",
    *,
    asset_id: int,
    budget: PageReadBudget | None = None,
) -> tuple[list[DiscoveredCandidate], set[str]]:
    """
    Replace each image-less page candidate with one candidate per main
    image found on that page. Returns the new candidate list and the set
    of page URLs that were expanded (so only the best image per page is
    recorded).
    """
    expanded: list[DiscoveredCandidate] = []
    expanded_pages: set[str] = set()
    budget = budget or PageReadBudget()

    for candidate in candidates:
        needs_reading = (
            candidate.candidate_image_bytes is None
            and not candidate.candidate_image_url
            and candidate.candidate_page_url
        )

        if not needs_reading:
            expanded.append(candidate)
            continue

        if not budget.take():
            diagnostics.no_image_address += 1
            continue

        failure, image_urls = read_page_images(candidate.candidate_page_url)

        if failure is not None and failure.value == "gone":
            diagnostics.page_gone += 1
            logger.info(
                "asset_id=%s page gone while looking for images: %s",
                asset_id,
                candidate.candidate_page_url,
            )
            continue

        if failure is not None or not image_urls:
            diagnostics.page_unreadable += 1
            logger.info(
                "asset_id=%s page unreadable or without usable images: %s",
                asset_id,
                candidate.candidate_page_url,
            )
            continue

        expanded_pages.add(candidate.candidate_page_url)

        for image_url in image_urls:
            # The page was just read successfully and the image comes
            # from its own HTML, so it needs no second page check.
            expanded.append(
                replace(
                    candidate,
                    candidate_image_url=image_url,
                    page_may_be_stale=False,
                )
            )

    return expanded, expanded_pages


def run_scan_for_asset(
    db: Session,
    *,
    asset: Asset,
    user_id: int,
    preference: MonitoringPreference,
    reference_path: Path,
    watermarked_path: Path | None,
    watermark_secret: bytes,
    providers: list[VisualSearchProvider] | None = None,
) -> ScanOutcome:
    """
    Execute one scan for a single asset: run every configured
    discovery provider, pool their candidates, re-verify each through
    our own pHash/watermark/ORB pipeline, and record or touch the
    resulting match rows (see record_or_touch_match for the dedup
    rule).

    One ScanJob row covers the whole run, whatever providers are
    configured -- its `provider` column holds every provider's name,
    comma-joined (e.g. "google-vision,rainforest-amazon,etsy"). There
    is no separate "found by which marketplace" column on a match;
    each MatchRecord's own source_name says which provider actually
    found it (see each provider's own DiscoveredCandidate
    construction, e.g. "Amazon (amazon.co.uk): ..." or "Etsy: ...").

    A provider that fails at construction time (bad/missing
    credential) raises before this function is even called -- see
    get_configured_providers(). A provider that fails at *search*
    time is isolated in _collect_candidates() instead, so one flaky
    provider never discards the other providers' results for this
    same scan; only a failure in the verification/database step below
    still fails the whole scan job (see both call sites' handling of
    that).
    """
    if providers is None:
        providers = get_configured_providers()

    provider_name = ",".join(provider.name for provider in providers)

    scan_job = create_scan_job(
        db,
        asset_id=asset.id,
        provider=provider_name,
    )
    scan_job = mark_scan_job_running(db, scan_job)

    failed_providers: list[str] = []

    candidates = _collect_candidates(
        providers,
        asset_id=asset.id,
        asset_title=asset.title,
        reference_path=reference_path,
        watermarked_path=watermarked_path,
        failed=failed_providers,
    )

    matches: list[MatchRecord] = []
    similar_pool: list[SimilarImage] = []
    new_match_count = 0
    diagnostics = ScanDiagnostics(
        candidates=len(candidates),
        providers_asked=len(providers),
        provider_failures=len(failed_providers),
    )

    page_budget = PageReadBudget()
    candidates, expanded_pages = _expand_pages_without_images(
        candidates, diagnostics, asset_id=asset.id, budget=page_budget
    )
    recorded_expanded_pages: set[str] = set()

    for candidate in candidates:
        if (
            candidate.candidate_page_url in expanded_pages
            and candidate.candidate_page_url in recorded_expanded_pages
        ):
            # This page already produced a match from another of its
            # images; one record per page is enough.
            continue

        candidate_bytes = candidate.candidate_image_bytes

        if candidate_bytes is None and candidate.candidate_image_url:
            # Real-provider path: the candidate only carries a URL, so
            # fetch the bytes ourselves before analysis.
            candidate_bytes = fetch_candidate_bytes(
                candidate.candidate_image_url
            )

        if candidate_bytes is None:
            # Could not retrieve this one candidate -- skip it rather
            # than failing the whole scan job.
            if candidate.candidate_image_url:
                diagnostics.image_unreachable += 1
                logger.info(
                    "asset_id=%s candidate skipped: image unreachable %s",
                    asset.id,
                    candidate.candidate_image_url,
                )
            else:
                diagnostics.no_image_address += 1
                logger.info(
                    "asset_id=%s candidate skipped: no image address "
                    "(page %s)",
                    asset.id,
                    candidate.candidate_page_url,
                )
            continue

        try:
            result = verify_candidate_image(
                reference_path=reference_path,
                reference_phash=asset.phash_value,
                expected_asset_id=asset.id,
                expected_user_id=user_id,
                candidate_content=candidate_bytes,
                watermark_secret=watermark_secret,
            )
        except (UploadValidationError, WatermarkError):
            # Not a decodable/comparable image -- skip, don't fail the
            # scan job over one bad candidate.
            diagnostics.not_comparable += 1
            logger.info(
                "asset_id=%s candidate skipped: not a comparable image %s",
                asset.id,
                candidate.candidate_image_url,
            )
            continue

        # One line per verified candidate, whatever the outcome, so a
        # surprising similarity figure can be traced to the exact image,
        # the hashes compared and the geometric evidence behind it.
        logger.info(
            "asset_id=%s verified candidate: image=%s page=%s "
            "bytes=%d ref_phash=%s cand_phash=%s distance=%d "
            "similarity=%.0f%% orb_good=%s orb_inliers=%s orb_ratio=%s "
            "signal=%s",
            asset.id,
            candidate.candidate_image_url,
            candidate.candidate_page_url,
            len(candidate_bytes),
            result.reference_phash,
            result.candidate_phash,
            result.phash_hamming_distance,
            result.phash_similarity_percent,
            result.orb.good_matches,
            result.orb.homography_inliers,
            result.orb.inlier_ratio_percent,
            result.overall_signal,
        )

        def _remember_as_similar() -> None:
            if is_reasonably_similar(
                result.phash_similarity_percent,
                result.orb.homography_inliers,
            ):
                similar_pool.append(
                    SimilarImage(
                        source_name=candidate.source_name,
                        source_url=candidate.source_url,
                        candidate_image_url=candidate.candidate_image_url,
                        candidate_page_url=candidate.candidate_page_url,
                        candidate_image_hash=result.candidate_phash,
                        similarity_percent=result.phash_similarity_percent,
                        orb_inliers=result.orb.homography_inliers,
                    )
                )

        if candidate.similar_only:
            # Only "visually similar" according to the search engine: it
            # can be shown for checking, but is never a match.
            diagnostics.below_threshold += 1
            _remember_as_similar()
            continue

        # The user's threshold applies to whole-image similarity. A copy
        # that is cropped, framed or shown in a mockup scores low there
        # but is still the same artwork, so geometric evidence (see
        # visual_verification.is_geometric_copy) qualifies on its own.
        should_alert = (
            result.watermark_matches_reference
            or result.phash_similarity_percent
            >= preference.alert_threshold_percent
            or is_geometric_copy(
                result.orb.homography_inliers,
                result.orb.inlier_ratio_percent,
            )
        )

        if not should_alert:
            diagnostics.below_threshold += 1
            _remember_as_similar()

            # "Closest" describes only the rejected candidates, so it is
            # always below the user's threshold and reads consistently.
            if (
                diagnostics.best_similarity_percent is None
                or result.phash_similarity_percent
                > diagnostics.best_similarity_percent
            ):
                diagnostics.best_similarity_percent = (
                    result.phash_similarity_percent
                )

            logger.info(
                "asset_id=%s candidate below threshold: %.0f%% < %.0f%% "
                "(orb good=%s inliers=%s ratio=%s) (%s)",
                asset.id,
                result.phash_similarity_percent,
                preference.alert_threshold_percent,
                result.orb.good_matches,
                result.orb.homography_inliers,
                result.orb.inlier_ratio_percent,
                candidate.candidate_image_url,
            )
            continue

        # A match that rests on the perceptual hash alone (no watermark, no
        # geometric evidence, not rated strong) is the shaky kind: small
        # previews of different pictures with a similar layout can hash
        # alike. When we know the page, read it and look for the artwork
        # at full size. Only a page we could read and that clearly does not
        # show the artwork drops the match; an unreadable page keeps it.
        page_confirmed_by_content = False
        hash_only = (
            not result.watermark_matches_reference
            and not is_geometric_copy(
                result.orb.homography_inliers,
                result.orb.inlier_ratio_percent,
            )
            and result.overall_signal not in HASH_ONLY_EXEMPT_SIGNALS
        )

        if hash_only and candidate.candidate_page_url:
            verdict = _page_verdict(
                candidate.candidate_page_url,
                reference_path=reference_path,
                asset=asset,
                user_id=user_id,
                watermark_secret=watermark_secret,
                threshold_percent=preference.alert_threshold_percent,
                budget=page_budget,
                strict=True,
            )

            if verdict is PageVerdict.ABSENT:
                diagnostics.page_unrelated += 1
                logger.info(
                    "asset_id=%s dropping hash-only match: page %s shows "
                    "no image that is the artwork (similarity %.0f%%, "
                    "orb inliers=%s)",
                    asset.id,
                    candidate.candidate_page_url,
                    result.phash_similarity_percent,
                    result.orb.homography_inliers,
                )
                continue

            page_confirmed_by_content = verdict is PageVerdict.SHOWS

        if (
            candidate.page_may_be_stale
            and candidate.candidate_page_url
            and not page_confirmed_by_content
        ):
            # The image matched, but is the page it was found on still
            # there, and does it really show the image? Dead pages and
            # unrelated ones (search-result pages, catalogue backends)
            # would only be noise for the user.
            page_status = check_candidate_page(
                candidate.candidate_page_url,
                candidate.candidate_image_url,
            )

            if (
                page_status is PageStatus.UNCONFIRMED
                and not should_show_match(
                    candidate.candidate_page_url, page_status
                )
                and _page_shows_reference(
                    candidate.candidate_page_url,
                    reference_path=reference_path,
                    asset=asset,
                    user_id=user_id,
                    watermark_secret=watermark_secret,
                    threshold_percent=preference.alert_threshold_percent,
                    budget=page_budget,
                )
            ):
                # The page's own images contain our artwork, so it is
                # a real appearance even though the HTML did not name
                # the exact image address the search engine reported.
                page_status = PageStatus.CONFIRMED

            if not should_show_match(
                candidate.candidate_page_url, page_status
            ):
                if page_status is PageStatus.GONE:
                    diagnostics.page_gone += 1
                else:
                    diagnostics.page_unrelated += 1

                logger.info(
                    "Dropping match for asset_id=%s: page %s is %s.",
                    asset.id,
                    candidate.candidate_page_url,
                    page_status.value,
                )
                continue

        already_known = (
            find_existing_match_for_dedup(
                db,
                asset_id=asset.id,
                candidate_page_url=candidate.candidate_page_url,
                candidate_image_hash=result.candidate_phash,
            )
            is not None
        )

        match_record = record_or_touch_match(
            db,
            asset_id=asset.id,
            scan_job_id=scan_job.id,
            source_name=candidate.source_name,
            source_url=candidate.source_url,
            candidate_image_url=candidate.candidate_image_url,
            candidate_page_url=candidate.candidate_page_url,
            candidate_image_hash=result.candidate_phash,
            similarity_percent=result.phash_similarity_percent,
            watermark_verified=result.watermark_payload is not None,
            watermark_matches_reference=(
                result.watermark_matches_reference
            ),
            overall_signal=result.overall_signal,
        )

        matches.append(match_record)
        diagnostics.recorded += 1

        if not already_known:
            new_match_count += 1

        if candidate.candidate_page_url in expanded_pages:
            recorded_expanded_pages.add(candidate.candidate_page_url)

    scan_job = mark_scan_job_completed(
        db,
        scan_job,
        candidate_count=diagnostics.candidates,
        match_count=len(matches),
    )

    # Keep why candidates did or did not become matches (counts only), so
    # "0 matches" can later be told apart from "nothing was searched".
    record_scan_diagnostics(
        db,
        scan_job_id=scan_job.id,
        candidates=diagnostics.candidates,
        no_image_address=diagnostics.no_image_address,
        image_unreachable=diagnostics.image_unreachable,
        not_comparable=diagnostics.not_comparable,
        below_threshold=diagnostics.below_threshold,
        page_gone=diagnostics.page_gone,
        page_unrelated=diagnostics.page_unrelated,
        page_unreadable=diagnostics.page_unreadable,
        recorded=diagnostics.recorded,
        best_similarity_percent=diagnostics.best_similarity_percent,
        providers_asked=diagnostics.providers_asked,
        provider_failures=diagnostics.provider_failures,
    )

    return ScanOutcome(
        scan_job=scan_job,
        matches=matches,
        provider_name=provider_name,
        diagnostics=diagnostics,
        new_match_count=new_match_count,
        similar_images=(
            [] if matches else pick_similar_images(similar_pool)
        ),
    )
