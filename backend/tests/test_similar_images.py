"""
Similar images: close-looking candidates that are not confirmed copies are
shown for the user to check. They are never matches, never emailed, capped
at 5, never padded, and follow the same plan rule for source links.
"""

import unittest
from unittest import mock

import test_scan_runner_providers as base
from app.models.match_record import MatchRecord
from app.schemas.asset import SimilarImageRead
from app.services.asset_paths import load_watermark_secret
from app.services.match_presentation import build_similar_image_response
from app.services.scan_runner import (
    MAX_SIMILAR_IMAGES,
    SimilarImage,
    is_reasonably_similar,
    pick_similar_images,
    run_scan_for_asset,
)
from app.services.visual_search_provider import DiscoveredCandidate
from app.services.visual_verification import (
    OrbComparison,
    VisualVerificationResult,
)


def _result(similarity, inliers=0, ratio=None, signal="NO_STRONG_VISUAL_MATCH",
            phash="aaaa000000000000"):
    return VisualVerificationResult(
        watermark_payload=None,
        watermark_matches_reference=False,
        reference_phash="af07927ae0c6c6b8",
        candidate_phash=phash,
        phash_hamming_distance=0,
        phash_similarity_percent=similarity,
        orb=OrbComparison(
            reference_keypoints=500,
            candidate_keypoints=500,
            good_matches=inliers,
            homography_inliers=inliers,
            inlier_ratio_percent=ratio,
        ),
        overall_signal=signal,
        review_recommended=False,
    )


def _candidate(n, *, similar_only=False):
    return DiscoveredCandidate(
        source_name=f"Source {n}",
        source_url=f"https://site{n}.example/p",
        candidate_image_url=f"https://site{n}.example/img.jpg",
        candidate_page_url=None if similar_only else f"https://site{n}.example/p",
        candidate_image_bytes=f"bytes-{n}".encode(),
        similar_only=similar_only,
    )


class SimilarImageScanTests(unittest.TestCase):
    def setUp(self):
        base.RunScanForAssetMultiProviderTests.setUp(self)
        # The user's default alert threshold.
        self.preference.alert_threshold_percent = 80.0

    def scan(self, candidates, results):
        """results maps the candidate bytes to a verification result."""
        with mock.patch(
            "app.services.scan_runner.verify_candidate_image",
            side_effect=lambda *, candidate_content, **_: results[
                candidate_content
            ],
        ):
            return run_scan_for_asset(
                self.db,
                asset=self.asset,
                user_id=self.user_id,
                preference=self.preference,
                reference_path=self.image_path,
                watermarked_path=None,
                watermark_secret=load_watermark_secret(),
                providers=[base._WorkingProvider("google-vision", candidates)],
            )

    def test_close_candidates_below_threshold_are_shown_not_matched(self):
        outcome = self.scan(
            [_candidate(1)],
            {b"bytes-1": _result(72.0, phash="1111000000000000")},
        )

        self.assertEqual(outcome.matches, [])
        self.assertEqual(len(outcome.similar_images), 1)
        self.assertEqual(self.db.query(MatchRecord).count(), 0)

    def test_nothing_close_shows_nothing(self):
        outcome = self.scan(
            [_candidate(1), _candidate(2)],
            {
                b"bytes-1": _result(51.0, inliers=2),
                b"bytes-2": _result(58.0, inliers=4, phash="2222000000000000"),
            },
        )

        self.assertEqual(outcome.similar_images, [])

    def test_at_most_five_best_first_and_never_padded(self):
        candidates = [_candidate(n) for n in range(1, 9)]
        results = {
            f"bytes-{n}".encode(): _result(
                60.0 + n * 2, phash=f"{n:04x}000000000000"
            )
            for n in range(1, 9)
        }
        # 60+2n >= 65 for n >= 3, so 6 qualify; only 5 may be shown.
        outcome = self.scan(candidates, results)

        self.assertEqual(len(outcome.similar_images), MAX_SIMILAR_IMAGES)
        shown = [s.similarity_percent for s in outcome.similar_images]
        self.assertEqual(shown, sorted(shown, reverse=True))
        self.assertEqual(shown[0], 76.0)

        few = self.scan(
            [_candidate(1), _candidate(2)],
            {
                b"bytes-1": _result(70.0, phash="3333000000000000"),
                b"bytes-2": _result(40.0, phash="4444000000000000"),
            },
        )
        self.assertEqual(len(few.similar_images), 1)

    def test_visually_similar_image_is_never_a_match_even_when_identical(self):
        outcome = self.scan(
            [_candidate(1, similar_only=True)],
            {
                b"bytes-1": _result(
                    100.0, inliers=900, ratio=95.0,
                    signal="STRONG_VISUAL_MATCH",
                )
            },
        )

        self.assertEqual(outcome.matches, [])
        self.assertEqual(self.db.query(MatchRecord).count(), 0)
        self.assertEqual(outcome.scan_job.match_count, 0)
        self.assertEqual(len(outcome.similar_images), 1)

    def test_visually_similar_image_far_from_the_artwork_is_dropped(self):
        outcome = self.scan(
            [_candidate(1, similar_only=True)],
            {b"bytes-1": _result(52.0, inliers=1)},
        )

        self.assertEqual(outcome.similar_images, [])

    def test_not_shown_when_a_copy_is_confirmed(self):
        outcome = self.scan(
            [_candidate(1), _candidate(2)],
            {
                b"bytes-1": _result(
                    99.0, inliers=500, ratio=90.0,
                    signal="STRONG_VISUAL_MATCH", phash="5555000000000000",
                ),
                b"bytes-2": _result(72.0, phash="6666000000000000"),
            },
        )

        self.assertEqual(len(outcome.matches), 1)
        self.assertEqual(outcome.similar_images, [])

    def test_scan_sends_no_email(self):
        with mock.patch(
            "app.services.alert_emails.send_new_match_alert"
        ) as send:
            self.scan(
                [_candidate(1)],
                {b"bytes-1": _result(72.0, phash="7777000000000000")},
            )

        send.assert_not_called()


class PickAndPlanTests(unittest.TestCase):
    def _item(self, n, sim, url=None, phash=None):
        return SimilarImage(
            source_name="s",
            source_url="https://s.example/p",
            candidate_image_url=url or f"https://s.example/{n}.jpg",
            candidate_page_url="https://s.example/p",
            candidate_image_hash=phash or f"{n:016x}",
            similarity_percent=sim,
            orb_inliers=0,
        )

    def test_repeats_are_removed(self):
        picked = pick_similar_images(
            [
                self._item(1, 80, url="https://s.example/a.jpg", phash="aa"),
                self._item(2, 79, url="https://s.example/a.jpg", phash="bb"),
                self._item(3, 78, phash="aa"),
            ]
        )
        self.assertEqual(len(picked), 1)

    def test_floor(self):
        self.assertFalse(is_reasonably_similar(64.0, 9))
        self.assertTrue(is_reasonably_similar(65.0, 0))
        self.assertTrue(is_reasonably_similar(50.0, 10))

    def test_free_plan_hides_where_it_was_seen(self):
        item = self._item(1, 70)
        free = build_similar_image_response(item, plan_type="Free")
        pro = build_similar_image_response(item, plan_type="Pro")

        self.assertTrue(free.source_locked)
        self.assertIsNone(free.source_url)
        self.assertIsNone(free.candidate_image_url)
        self.assertIsNone(free.candidate_page_url)
        self.assertIsNone(free.source_name)
        self.assertEqual(free.similarity_percent, 70)
        self.assertFalse(pro.source_locked)
        self.assertEqual(pro.candidate_image_url, item.candidate_image_url)
        self.assertIsInstance(pro, SimilarImageRead)


class VisionSimilarImagesTests(unittest.TestCase):
    def _find(self, web_detection):
        import pathlib
        import tempfile

        from test_google_vision_candidates import _provider

        with tempfile.TemporaryDirectory() as tmp:
            path = pathlib.Path(tmp) / "ref.png"
            path.write_bytes(b"\x89PNG")
            provider = _provider(web_detection)
            found = provider.find_candidates(
                asset_id=1,
                asset_title="t",
                reference_original_path=path,
                reference_watermarked_path=None,
            )
            return provider, found

    def test_visually_similar_images_are_flagged_and_cost_no_extra_call(self):
        provider, found = self._find(
            {
                "fullMatchingImages": [{"url": "https://cdn.example/a.jpg"}],
                "visuallySimilarImages": [
                    {"url": "https://cdn.example/s1.jpg"},
                    {"url": "https://cdn.example/a.jpg"},  # already a match
                    {"url": "https://cdn.example/s2.jpg"},
                ],
            }
        )

        provider._session.post.assert_called_once()
        similar = [c for c in found if c.similar_only]
        self.assertEqual(
            [c.candidate_image_url for c in similar],
            ["https://cdn.example/s1.jpg", "https://cdn.example/s2.jpg"],
        )
        self.assertFalse(found[0].similar_only)

    def test_only_the_first_few_similar_images_are_passed_on(self):
        from app.services.google_vision_visual_search import (
            MAX_SIMILAR_CANDIDATES,
        )

        _, found = self._find(
            {
                "visuallySimilarImages": [
                    {"url": f"https://cdn.example/s{n}.jpg"} for n in range(50)
                ]
            }
        )

        self.assertEqual(len(found), MAX_SIMILAR_CANDIDATES)


if __name__ == "__main__":
    unittest.main()
