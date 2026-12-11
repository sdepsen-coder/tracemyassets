"""
Paddle reconciliation: repairs what a missed webhook would have done, never
twice, never from a stale state, and changes nothing in report mode.
"""

import unittest
from unittest import mock

import httpx
import test_paddle_billing as pb
from test_credit_packs import one_time, paid, refund
from app.core.config import parse_paddle_reconcile_mode, settings
from app.models.paddle import PaddleSubscription, PaddleTransaction
from app.services import paddle_billing, paddle_reconcile

API = "https://sandbox-api.paddle.com"


class FakeResponse:
    def __init__(self, body, status=200):
        self._body = body
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise httpx.HTTPStatusError(
                "boom",
                request=httpx.Request("GET", API),
                response=httpx.Response(self.status_code),
            )

    def json(self):
        return self._body


def listing(rows, *, next_url=None):
    return {
        "data": rows,
        "meta": {
            "pagination": {"has_more": bool(next_url), "next": next_url}
        },
    }


def remote_subscription(user_id, *, sub="sub_1", status="active",
                        updated="2026-10-05T10:00:00Z", scheduled=None):
    data = pb.event(
        "subscription.updated",
        user_id=user_id,
        sub=sub,
        status=status,
        scheduled=scheduled,
    )["data"]
    data["updated_at"] = updated
    return data


class ReconcileCase(pb.PaddleCase):
    def setUp(self):
        super().setUp()
        self.routes = {}
        self.calls = []

        def fake_get(url, headers=None, params=None, timeout=None):
            self.calls.append((url, params))
            path = url.removeprefix(API)
            answer = self.routes.get(path)

            if isinstance(answer, FakeResponse):
                return answer
            if answer is None:
                return FakeResponse(listing([]))
            return FakeResponse(answer)

        patch = mock.patch.object(
            paddle_reconcile.httpx, "get", side_effect=fake_get
        )
        patch.start()
        self.addCleanup(patch.stop)

    def run_reconcile(self, apply):
        report = paddle_reconcile.reconcile(self.db, apply=apply)
        self.db.expire_all()
        return report


class SubscriptionReconcileTests(ReconcileCase):
    def test_a_missed_subscription_is_found_and_repaired_once(self):
        self.routes["/subscriptions"] = listing(
            [remote_subscription(self.user.id)]
        )

        report = self.run_reconcile(apply=True)

        self.assertEqual(report.subscriptions_differing, 1)
        self.assertEqual(self.refresh().plan_type, "Pro")
        self.assertEqual(self.balance(), pb.PRO_CREDITS)

        again = self.run_reconcile(apply=True)

        self.assertEqual(again.subscriptions_differing, 0)
        self.assertEqual(self.balance(), pb.PRO_CREDITS)

    def test_report_mode_changes_nothing(self):
        self.routes["/subscriptions"] = listing(
            [remote_subscription(self.user.id)]
        )

        report = self.run_reconcile(apply=False)

        self.assertEqual(report.subscriptions_differing, 1)
        self.assertEqual(self.refresh().plan_type, "Free")
        self.assertEqual(self.balance(), 0)
        self.assertIsNone(self.db.get(PaddleSubscription, "sub_1"))

    def test_a_missed_cancellation_is_found_through_the_single_lookup(self):
        self.apply(pb.event("subscription.created", user_id=self.user.id))
        self.assertEqual(self.refresh().plan_type, "Pro")

        # Not in the live list any more; Paddle says it is canceled.
        self.routes["/subscriptions/sub_1"] = {
            "data": remote_subscription(
                self.user.id, status="canceled", updated="2026-10-20T10:00:00Z"
            )
        }

        report = self.run_reconcile(apply=True)

        self.assertEqual(report.subscriptions_differing, 1)
        self.assertEqual(self.refresh().plan_type, "Free")

    def test_a_newer_state_of_ours_is_not_overwritten(self):
        self.apply(
            pb.event(
                "subscription.updated",
                user_id=self.user.id,
                status="canceled",
                occurred="2026-10-10T10:00:00Z",
            )
        )
        self.routes["/subscriptions"] = listing(
            [remote_subscription(self.user.id, updated="2026-10-01T10:00:00Z")]
        )

        report = self.run_reconcile(apply=True)

        self.assertEqual(report.subscriptions_differing, 0)
        self.assertEqual(self.db.get(PaddleSubscription, "sub_1").status, "canceled")

    def test_a_subscription_with_no_matching_user_is_reported_not_created(self):
        self.routes["/subscriptions"] = listing(
            [remote_subscription(user_id=999999)]
        )

        with self.assertLogs("tracemyassets.paddle.reconcile", level="ERROR"):
            report = self.run_reconcile(apply=True)

        self.assertEqual(report.subscriptions_without_user, 1)
        self.assertIsNone(self.db.get(PaddleSubscription, "sub_1"))


class PaymentReconcileTests(ReconcileCase):
    def paid_data(self):
        return paid(user_id=self.user.id)["data"]

    def test_a_missed_credit_pack_is_credited_once(self):
        self.routes["/transactions"] = listing([self.paid_data()])

        report = self.run_reconcile(apply=True)

        self.assertEqual(report.transactions_missing, 1)
        self.assertEqual(self.balance(), 10)
        self.assertIsNotNone(self.db.get(PaddleTransaction, "txn_1"))

        again = self.run_reconcile(apply=True)

        self.assertEqual(again.transactions_missing, 0)
        self.assertEqual(self.balance(), 10)

    def test_report_mode_does_not_credit(self):
        self.routes["/transactions"] = listing([self.paid_data()])

        report = self.run_reconcile(apply=False)

        self.assertEqual(report.transactions_missing, 1)
        self.assertEqual(self.balance(), 0)
        self.assertIsNone(self.db.get(PaddleTransaction, "txn_1"))

    def test_a_payment_the_webhook_already_handled_is_left_alone(self):
        self.apply(paid(user_id=self.user.id))
        self.routes["/transactions"] = listing([self.paid_data()])

        report = self.run_reconcile(apply=True)

        self.assertEqual(report.transactions_missing, 0)
        self.assertEqual(self.balance(), 10)

    def test_a_missed_full_refund_takes_back_unspent_credits(self):
        self.apply(paid(user_id=self.user.id))
        self.assertEqual(self.balance(), 10)
        self.routes["/adjustments"] = listing([refund()["data"]])

        report = self.run_reconcile(apply=True)

        self.assertEqual(report.adjustments_differing, 1)
        self.assertEqual(self.balance(), 0)

        again = self.run_reconcile(apply=True)

        self.assertEqual(again.adjustments_differing, 0)
        self.assertEqual(self.balance(), 0)


class SafetyTests(ReconcileCase):
    def test_a_rejected_transactions_query_does_not_stop_the_rest(self):
        self.routes["/subscriptions"] = listing(
            [remote_subscription(self.user.id)]
        )
        self.routes["/transactions"] = FakeResponse({}, status=400)

        report = self.run_reconcile(apply=True)

        self.assertEqual(self.refresh().plan_type, "Pro")
        self.assertEqual(len(report.errors), 1)
        self.assertIn("transactions", report.errors[0])
        self.assertIn("status=400", report.errors[0])

    def test_error_text_never_contains_the_key_or_the_body(self):
        self.routes["/subscriptions"] = FakeResponse(
            {"error": "secret-body"}, status=500
        )

        report = self.run_reconcile(apply=True)

        text = " ".join(report.errors)
        self.assertNotIn("secret-body", text)
        self.assertNotIn(settings.paddle_api_key, text)

    def test_no_api_key_means_no_request(self):
        with mock.patch.object(settings, "paddle_api_key", ""):
            report = paddle_reconcile.reconcile(self.db, apply=True)

        self.assertEqual(self.calls, [])
        self.assertEqual(len(report.errors), 1)

    def test_a_next_link_to_another_host_is_not_followed(self):
        self.routes["/subscriptions"] = listing(
            [], next_url="https://evil.example/subscriptions?after=x"
        )

        self.run_reconcile(apply=True)

        self.assertFalse(
            any("evil.example" in url for url, _ in self.calls)
        )

    def test_the_next_link_on_paddles_own_host_is_followed(self):
        self.routes["/subscriptions"] = listing(
            [], next_url=f"{API}/subscriptions?after=sub_9"
        )
        self.routes["/subscriptions?after=sub_9"] = listing([])

        self.run_reconcile(apply=False)

        self.assertTrue(
            any(url.endswith("after=sub_9") for url, _ in self.calls)
        )


class ModeAndJobTests(unittest.TestCase):
    def test_mode_parsing(self):
        self.assertEqual(parse_paddle_reconcile_mode(None), "off")
        self.assertEqual(parse_paddle_reconcile_mode("yes"), "off")
        self.assertEqual(parse_paddle_reconcile_mode(" Report "), "report")
        self.assertEqual(parse_paddle_reconcile_mode("APPLY"), "apply")

    def test_the_job_does_nothing_while_off(self):
        from app.services import scheduler

        with mock.patch.object(
            settings, "paddle_reconcile_mode", "off"
        ), mock.patch.object(paddle_reconcile, "reconcile") as run:
            scheduler.paddle_reconcile_job()

        run.assert_not_called()

    def test_the_job_passes_the_mode_on(self):
        from app.services import scheduler

        for mode, expected in (("report", False), ("apply", True)):
            with mock.patch.object(
                settings, "paddle_reconcile_mode", mode
            ), mock.patch.object(paddle_reconcile, "reconcile") as run:
                scheduler.paddle_reconcile_job()

            self.assertEqual(run.call_args.kwargs, {"apply": expected})


if __name__ == "__main__":
    unittest.main()
