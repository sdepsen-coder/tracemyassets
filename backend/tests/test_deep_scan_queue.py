"""
Deep scan queue: the request only checks and charges, a worker runs the scan,
the browser polls. Credits stay safe on every path.
"""

import json
from datetime import timedelta
from types import SimpleNamespace
from unittest import mock

import test_deep_scan_endpoint as base
from app.api.v1.endpoints import assets as assets_endpoints
from app.api.v1.endpoints.assets import router as assets_router
from app.core.config import settings
from app.crud.asset import delete_asset
from app.crud.scan_diagnostic import record_scan_diagnostics
from app.crud.scan_job import create_scan_job, mark_scan_job_completed
from app.models.credit_entry import CreditEntry
from app.models.deep_scan_task import DeepScanTask
from app.services import credits, deep_scan_queue
from app.services.scan_runner import ScanDiagnostics, SimilarImage


def fake_outcome(db, asset, *, providers_asked=1, failures=0, similar=()):
    job = create_scan_job(db, asset_id=asset.id, provider="serpapi-lens")
    job = mark_scan_job_completed(db, job, candidate_count=2, match_count=0)
    diagnostics = ScanDiagnostics(
        candidates=2,
        below_threshold=2,
        providers_asked=providers_asked,
        provider_failures=failures,
    )
    record_scan_diagnostics(
        db,
        scan_job_id=job.id,
        candidates=diagnostics.candidates,
        no_image_address=0,
        image_unreachable=0,
        not_comparable=0,
        below_threshold=diagnostics.below_threshold,
        page_gone=0,
        page_unrelated=0,
        page_unreadable=0,
        recorded=0,
        best_similarity_percent=None,
        providers_asked=providers_asked,
        provider_failures=failures,
    )
    return SimpleNamespace(
        scan_job=job,
        matches=[],
        provider_name="serpapi-lens",
        diagnostics=diagnostics,
        new_match_count=0,
        similar_images=list(similar),
    )


class QueueCase(base.EndpointTestCase):
    def setUp(self):
        super().setUp()
        self.client = self._client(assets_router)

        for name, value in (
            ("serpapi_api_key", "key"),
            ("public_backend_url", "https://api.example.com"),
            ("serpapi_daily_limit", 5),
            ("serpapi_monthly_limit", 50),
            ("deep_scan_queue_enabled", True),
            ("scan_scheduler_enabled", True),
        ):
            patcher = mock.patch.object(settings, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

        for target in (assets_endpoints, deep_scan_queue):
            patcher = mock.patch.object(
                target, "get_deep_scan_providers", return_value=[object()]
            )
            patcher.start()
            self.addCleanup(patcher.stop)

        # A throw-away value; the real watermark secret is never used here.
        env = mock.patch.dict("os.environ", {"WATERMARK_SECRET_HEX": "00" * 32})
        env.start()
        self.addCleanup(env.stop)

        execute = mock.patch.object(assets_endpoints, "_execute_scan")
        self.execute = execute.start()
        self.addCleanup(execute.stop)

        self.asset = self._asset()
        # The welcome credits are normally granted at the first charge.
        credits.ensure_welcome_grant(self.db, self.owner.id)
        self.db.commit()

    def balance(self):
        return credits.get_balance(self.db, self.owner.id)

    def post(self, asset=None):
        return self.client.post(
            f"/api/v1/assets/{(asset or self.asset).id}/deep-scan"
        )

    def worker(self, **outcome_kwargs):
        def fake_run(db, *, asset, **_):
            return fake_outcome(db, asset, **outcome_kwargs)

        with mock.patch.object(
            deep_scan_queue, "run_scan_for_asset", side_effect=fake_run
        ):
            db = self.session_factory()
            try:
                return deep_scan_queue.process_queue(db)
            finally:
                db.close()

    def task(self):
        self.db.expire_all()
        return self.db.query(DeepScanTask).order_by(DeepScanTask.id.desc()).first()


class EnqueueTests(QueueCase):
    def test_the_request_charges_queues_and_returns_at_once(self):
        before = self.balance()

        response = self.post()

        self.assertEqual(response.status_code, 202)
        body = response.json()
        self.assertTrue(body["queued"])
        self.assertEqual(body["status"], "queued")
        self.assertEqual(self.balance(), before - 1)
        self.assertEqual(self.task().status, "queued")
        self.execute.assert_not_called()

    def test_the_queue_is_off_unless_the_worker_is_on_too(self):
        with mock.patch.object(settings, "scan_scheduler_enabled", False):
            self.assertFalse(deep_scan_queue.queue_enabled())

        with mock.patch.object(settings, "deep_scan_queue_enabled", False):
            self.assertFalse(deep_scan_queue.queue_enabled())

    def test_a_second_scan_of_the_same_artwork_is_refused_without_charge(self):
        self.post()
        before = self.balance()

        response = self.post()

        self.assertEqual(response.status_code, 409)
        self.assertEqual(self.balance(), before)

    def test_a_user_cannot_pile_up_scans(self):
        for _ in range(deep_scan_queue.MAX_ACTIVE_PER_USER):
            self.assertEqual(self.post(self._asset()).status_code, 202)

        before = self.balance()
        response = self.post(self._asset())

        self.assertEqual(response.status_code, 429)
        self.assertEqual(self.balance(), before)


class WorkerTests(QueueCase):
    def test_a_finished_scan_is_returned_by_the_poll(self):
        self.post()
        similar = SimilarImage(
            source_name="Shop",
            source_url="https://shop.example/p",
            candidate_image_url="https://shop.example/i.jpg",
            candidate_page_url="https://shop.example/p",
            candidate_image_hash="ab" * 8,
            similarity_percent=72.0,
            orb_inliers=3,
        )

        self.assertEqual(self.worker(similar=[similar]), 1)

        task = self.task()
        self.assertEqual(task.status, "done")
        self.assertFalse(task.credit_refunded)

        body = self.client.get(
            f"/api/v1/assets/{self.asset.id}/deep-scan/{task.id}"
        ).json()

        self.assertEqual(body["status"], "done")
        self.assertEqual(body["result"]["provider"], "serpapi-lens")
        self.assertEqual(body["result"]["diagnostics"]["candidates"], 2)
        self.assertEqual(
            body["result"]["similar_images"][0]["candidate_image_url"],
            "https://shop.example/i.jpg",
        )
        self.assertEqual(body["result"]["matches"], [])

    def test_a_scan_where_no_search_could_be_made_gives_the_credit_back(self):
        before = self.balance()
        self.post()

        self.worker(providers_asked=1, failures=1)

        self.assertEqual(self.balance(), before)
        self.assertTrue(self.task().credit_refunded)

        body = self.client.get(
            f"/api/v1/assets/{self.asset.id}/deep-scan/{self.task().id}"
        ).json()
        self.assertTrue(body["result"]["credit_refunded"])

    def test_a_crash_fails_the_task_and_returns_the_credit_once(self):
        before = self.balance()
        self.post()

        with mock.patch.object(
            deep_scan_queue, "run_scan_for_asset", side_effect=RuntimeError("secret detail")
        ):
            db = self.session_factory()
            deep_scan_queue.process_queue(db)
            db.close()

        task = self.task()
        self.assertEqual(task.status, "failed")
        self.assertNotIn("secret detail", task.error_message)
        self.assertEqual(self.balance(), before)

        body = self.client.get(
            f"/api/v1/assets/{self.asset.id}/deep-scan/{task.id}"
        ).json()
        self.assertEqual(body["status"], "failed")
        self.assertTrue(body["credit_refunded"])
        self.assertNotIn("secret detail", json.dumps(body))

    def test_only_one_worker_gets_a_task(self):
        self.post()
        first = self.session_factory()
        second = self.session_factory()

        got_first = deep_scan_queue.claim_next(first)
        got_second = deep_scan_queue.claim_next(second)

        self.assertIsNotNone(got_first)
        self.assertIsNone(got_second)
        first.close()
        second.close()

    def test_an_artwork_deleted_while_waiting_returns_the_credit(self):
        before = self.balance()
        self.post()
        db = self.session_factory()
        db.query(DeepScanTask).update({DeepScanTask.asset_id: 999999})
        db.commit()
        db.close()

        self.worker()

        self.assertEqual(self.task().status, "failed")
        self.assertEqual(self.balance(), before)


class RecoveryTests(QueueCase):
    def test_a_task_left_running_is_failed_and_refunded_once(self):
        before = self.balance()
        self.post()
        db = self.session_factory()
        deep_scan_queue.claim_next(db)
        stale = deep_scan_queue._now() - timedelta(
            minutes=settings.deep_scan_stuck_minutes + 1
        )
        db.query(DeepScanTask).update({DeepScanTask.started_at: stale})
        db.commit()

        self.assertEqual(deep_scan_queue.recover_stuck_tasks(db), 1)
        self.assertEqual(deep_scan_queue.recover_stuck_tasks(db), 0)
        db.close()

        self.assertEqual(self.task().status, "failed")
        self.assertEqual(self.balance(), before)
        refunds = self.db.query(CreditEntry).filter(CreditEntry.reason == "refund")
        self.assertEqual(refunds.count(), 1)

    def test_a_task_that_just_started_is_left_alone(self):
        self.post()
        db = self.session_factory()
        deep_scan_queue.claim_next(db)

        self.assertEqual(deep_scan_queue.recover_stuck_tasks(db), 0)
        db.close()

    def test_old_finished_tasks_are_purged(self):
        self.post()
        self.worker()
        db = self.session_factory()
        old = deep_scan_queue._now() - timedelta(
            days=deep_scan_queue.KEEP_FINISHED_DAYS + 1
        )
        db.query(DeepScanTask).update({DeepScanTask.finished_at: old})
        db.commit()

        self.assertEqual(deep_scan_queue.purge_finished_tasks(db), 1)
        db.close()


class AccessTests(QueueCase):
    def test_someone_elses_task_is_not_found(self):
        self.post()
        task_id = self.task().id
        other = self._user("other@example.com", "Internal")
        other_asset = self._asset(user=other)
        self.current_user = other

        response = self.client.get(
            f"/api/v1/assets/{other_asset.id}/deep-scan/{task_id}"
        )

        self.assertEqual(response.status_code, 404)

    def test_a_queued_task_reports_its_place_in_line(self):
        self.post()

        body = self.client.get(
            f"/api/v1/assets/{self.asset.id}/deep-scan/{self.task().id}"
        ).json()

        self.assertEqual(body["status"], "queued")
        self.assertEqual(body["position"], 1)
        self.assertIsNone(body["result"])

    def test_deleting_the_artwork_removes_its_tasks(self):
        self.post()
        db = self.session_factory()
        asset = db.get(type(self.asset), self.asset.id)

        delete_asset(db, asset=asset)
        db.commit()
        db.close()

        self.assertEqual(self.db.query(DeepScanTask).count(), 0)
