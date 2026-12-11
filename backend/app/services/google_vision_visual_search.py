"""
Google Cloud Vision Web Detection provider.

Selected via VISUAL_SEARCH_PROVIDER=google-vision (see
app.services.visual_search_provider.get_configured_provider) --
this class itself has no FastAPI/endpoint wiring of its own.

Uses a Google Cloud service account rather than a plain API key. This
matches the path the Cloud Console guides you toward for a server-side
script accessing its own application's data: when the "Create
credentials" wizard asks "What data will you be accessing?", choose
"Application data" (not "User data" -- that's for accessing another
Google user's personal data via OAuth consent, which does not apply
here).

Setup (do this yourself -- Claude does not create accounts, service
accounts, or keys on your behalf):
    1. Google Cloud Console -> APIs & Services -> Credentials ->
       Create credentials -> choose "Application data". This creates
       a service account.
    2. Give it a name/description -> "Create and continue" -> grant
       it the "Project > Owner" role (fine for getting started; a
       narrower role can be set later for production) -> "Continue"
       -> "Done".
    3. Click the service account's email -> "Keys" tab -> "Add key"
       -> "Create new key" -> JSON. A .json file downloads.

Two ways to supply that key, tried in this order:
    1. GOOGLE_APPLICATION_CREDENTIALS_JSON -- the *contents* of the
       downloaded JSON file, pasted directly into an env var. Use
       this on platforms like Railway/Render where uploading an
       arbitrary file isn't practical -- paste the whole JSON blob
       as the variable's value in the dashboard.
    2. GOOGLE_APPLICATION_CREDENTIALS -- a file *path* (local dev),
       e.g. in PowerShell:
       $env:GOOGLE_APPLICATION_CREDENTIALS = "C:\\path\\to\\key.json"

Requires: pip install google-auth
(Deliberately not the full google-cloud-vision client library -- that
pulls in grpc and other heavy dependencies for a single REST call.)
"""

from __future__ import annotations

import base64
import json
import logging
import os

import google.auth
from google.auth.transport.requests import AuthorizedSession
from google.oauth2 import service_account

from app.core.config import settings
from app.db.session import SessionLocal
from app.services.provider_budget import reserve_units
from app.services.visual_search_provider import (
    DiscoveredCandidate,
    truncate_source_name,
)

VISION_API_URL = "https://vision.googleapis.com/v1/images:annotate"
REQUEST_TIMEOUT_SECONDS = 15.0
CLOUD_PLATFORM_SCOPE = "https://www.googleapis.com/auth/cloud-platform"


BUDGET_KEY = "vision"

# visuallySimilarImages comes back in the same response as the matches, so
# reading it costs no extra Vision call. Each one we look at does cost a
# download inside the scan, so only the first few are passed on.
MAX_SIMILAR_CANDIDATES = 8

logger = logging.getLogger(__name__)

MAX_ERROR_MESSAGE_CHARS = 300


class VisionResponseError(RuntimeError):
    """Vision answered HTTP 200 but reported a failure for the image.

    Raised so the scan runner counts this provider as failed, instead of
    reading the empty result as "the search returned no pages".
    """


def _describe_vision_error(error: object) -> str:
    """A short, secret-free description of a Vision `error` object.

    Only the numeric code and the message are used (never the request or
    the response body), and the message is truncated.
    """
    if not isinstance(error, dict):
        return "unrecognised error object"

    code = error.get("code")
    message = str(error.get("message") or "").strip()

    if len(message) > MAX_ERROR_MESSAGE_CHARS:
        message = message[:MAX_ERROR_MESSAGE_CHARS] + "..."

    return f"code={code!r} message={message!r}"


class GoogleVisionWebDetectionProvider:
    """
    Discovery provider backed by Google Cloud Vision's Web Detection.

    Returns pages where a visually similar (or identical) image was
    found on the web. Like every provider, it never computes its own
    similarity score or watermark verdict -- the scan pipeline always
    re-verifies each candidate through verify_candidate_image().
    """

    name = "google-vision"

    def __init__(
        self,
        credentials_path: str | None = None,
        max_results: int = 20,
    ) -> None:
        credentials_json = os.getenv("GOOGLE_APPLICATION_CREDENTIALS_JSON")

        if credentials_json:
            # Production (e.g. Railway): the service account key lives
            # in an env var, not a file on disk -- build credentials
            # directly from the parsed JSON, no temp file needed.
            info = json.loads(credentials_json)
            credentials = service_account.Credentials.from_service_account_info(
                info,
                scopes=[CLOUD_PLATFORM_SCOPE],
            )
        elif credentials_path:
            credentials = (
                service_account.Credentials.from_service_account_file(
                    credentials_path,
                    scopes=[CLOUD_PLATFORM_SCOPE],
                )
            )
        else:
            # Local dev fallback: reads GOOGLE_APPLICATION_CREDENTIALS
            # (a file path) via the standard google-auth mechanism.
            credentials, _ = google.auth.default(
                scopes=[CLOUD_PLATFORM_SCOPE]
            )

        self._session = AuthorizedSession(credentials)
        self.max_results = max_results

    def _reserve_request(self, asset_id: int) -> None:
        """Count this Vision call against the allowance, or raise."""
        db = SessionLocal()

        try:
            reserve_units(
                db,
                BUDGET_KEY,
                1,
                daily_limit=settings.vision_daily_limit,
                monthly_limit=settings.vision_monthly_limit,
                asset_id=asset_id,
            )
        finally:
            db.close()

    def find_candidates(
        self,
        *,
        asset_id: int,
        asset_title: str,
        reference_original_path,
        reference_watermarked_path,
    ) -> list[DiscoveredCandidate]:
        self._reserve_request(asset_id)

        with open(reference_original_path, "rb") as handle:
            encoded_image = base64.b64encode(handle.read()).decode("ascii")

        body = {
            "requests": [
                {
                    "image": {"content": encoded_image},
                    "features": [
                        {
                            "type": "WEB_DETECTION",
                            "maxResults": self.max_results,
                        }
                    ],
                }
            ]
        }

        response = self._session.post(
            VISION_API_URL,
            json=body,
            timeout=REQUEST_TIMEOUT_SECONDS,
        )

        if not response.ok:
            raise RuntimeError(
                f"Vision API request failed ({response.status_code}): "
                f"{response.text}"
            )

        payload = response.json()
        responses = payload.get("responses") or []

        if not responses:
            logger.error(
                "Vision returned no responses entry for asset_id=%s",
                asset_id,
            )
            raise VisionResponseError("Vision returned no response entry")

        first_response = responses[0] or {}

        # Vision can answer HTTP 200 and still report a failure for the
        # image inside responses[0]["error"].
        if first_response.get("error"):
            description = _describe_vision_error(first_response["error"])
            logger.error(
                "Vision reported an error for asset_id=%s: %s",
                asset_id,
                description,
            )
            raise VisionResponseError(
                f"Vision reported an error ({description})"
            )

        web_detection = first_response.get("webDetection", {})

        candidates: list[DiscoveredCandidate] = []

        for page in web_detection.get("pagesWithMatchingImages", []):
            page_url = page.get("url")
            page_title = page.get("pageTitle") or "Google Web Detection"

            matching_images = page.get(
                "fullMatchingImages", []
            ) or page.get("partialMatchingImages", [])
            image_url = (
                matching_images[0]["url"] if matching_images else None
            )

            candidates.append(
                DiscoveredCandidate(
                    source_name=truncate_source_name(page_title),
                    source_url=page_url,
                    candidate_image_url=image_url,
                    candidate_page_url=page_url,
                    candidate_image_bytes=None,  # scan pipeline fetches it
                    # Web Detection reports pages from an old crawl.
                    page_may_be_stale=True,
                )
            )

        # Web Detection also lists matching *images* on their own, with no
        # page attached. They are direct addresses of exact and partial
        # copies, so they are worth checking too.
        seen_images = {
            candidate.candidate_image_url
            for candidate in candidates
            if candidate.candidate_image_url
        }

        for key in ("fullMatchingImages", "partialMatchingImages"):
            for image in web_detection.get(key, []):
                image_url = image.get("url")

                if not image_url or image_url in seen_images:
                    continue

                seen_images.add(image_url)
                candidates.append(
                    DiscoveredCandidate(
                        source_name="Google image match",
                        # No page is known, so the image address itself
                        # is the link back to where the copy was seen.
                        source_url=image_url,
                        candidate_image_url=image_url,
                        candidate_page_url=None,
                        candidate_image_bytes=None,
                    )
                )

        # Images Google only calls "visually similar". They are not matches:
        # the scan pipeline may show the close ones for the user to check.
        similar_added = 0

        for image in web_detection.get("visuallySimilarImages", []):
            if similar_added >= MAX_SIMILAR_CANDIDATES:
                break

            image_url = image.get("url")

            if not image_url or image_url in seen_images:
                continue

            seen_images.add(image_url)
            similar_added += 1
            candidates.append(
                DiscoveredCandidate(
                    source_name="Google similar image",
                    source_url=image_url,
                    candidate_image_url=image_url,
                    candidate_page_url=None,
                    candidate_image_bytes=None,
                    similar_only=True,
                )
            )

        return candidates
