import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from sqlalchemy import select

import test_deep_scan_endpoint as base
from app.core.config import settings
from app.models.email_verification import VerifiedUser
from app.models.onboarding_nudge import OnboardingNudge
from app.models.user_suspension import UserSuspension
from app.services import onboarding_nudge

NOW = datetime(2026, 12, 20, 12, 0, tzinfo=timezone.utc)


class NudgeTests(base.EndpointTestCase):
    def _aged(self, email: str, hours: float):
        user = self._user(email, "Free")
        user.created_at = NOW - timedelta(hours=hours)
        self.db.commit()

        return user

    def _send(self, accepted: bool = True):
        with mock.patch.object(onboarding_nudge, "email_enabled", return_value=True), \
             mock.patch.object(
                 onboarding_nudge, "send_email", return_value=accepted
             ) as send:
            sent = onboarding_nudge.send_due_nudges(self.db, now=NOW)

        return sent, send

    def test_an_account_without_artwork_gets_one_email(self) -> None:
        user = self._aged("a@example.com", 30)

        sent, send = self._send()

        self.assertEqual(sent, 1)
        self.assertEqual(send.call_args.kwargs["to"], user.email)
        self.assertIsNotNone(self.db.get(OnboardingNudge, user.id))

        sent_again, _ = self._send()

        self.assertEqual(sent_again, 0)

    def test_too_new_and_too_old_accounts_get_nothing(self) -> None:
        self._aged("new@example.com", 5)
        self._aged("old@example.com", 100)

        sent, send = self._send()

        self.assertEqual(sent, 0)
        send.assert_not_called()

    def test_an_account_with_an_artwork_gets_nothing(self) -> None:
        user = self._aged("has@example.com", 30)
        self._asset(user=user)

        sent, _ = self._send()

        self.assertEqual(sent, 0)

    def test_a_suspended_account_gets_nothing(self) -> None:
        user = self._aged("bad@example.com", 30)
        self.db.add(UserSuspension(user_id=user.id))
        self.db.commit()

        sent, _ = self._send()

        self.assertEqual(sent, 0)

    def test_an_unconfirmed_address_gets_nothing(self) -> None:
        user = self._aged("unconfirmed@example.com", 30)

        with mock.patch.object(settings, "email_verification_required", True):
            sent, _ = self._send()

            self.assertEqual(sent, 0)

            self.db.add(VerifiedUser(user_id=user.id))
            self.db.commit()
            sent, _ = self._send()

        self.assertEqual(sent, 1)

    def test_a_failed_send_is_not_remembered(self) -> None:
        user = self._aged("retry@example.com", 30)

        sent, _ = self._send(accepted=False)

        self.assertEqual(sent, 0)
        self.assertIsNone(self.db.get(OnboardingNudge, user.id))

        sent, _ = self._send(accepted=True)

        self.assertEqual(sent, 1)

    def test_nothing_is_sent_without_an_email_key(self) -> None:
        self._aged("nokey@example.com", 30)

        with mock.patch.object(onboarding_nudge, "email_enabled", return_value=False):
            self.assertEqual(onboarding_nudge.send_due_nudges(self.db, now=NOW), 0)

        self.assertEqual(list(self.db.scalars(select(OnboardingNudge))), [])

    def test_the_email_is_short_and_says_it_is_one_time(self) -> None:
        subject, html, text = onboarding_nudge.build_nudge_email()

        self.assertIn("/protect", text)
        self.assertIn("one-time", text)
        self.assertIn("one-time", html)
        self.assertLess(len(subject), 60)

    def test_the_job_is_off_by_default(self) -> None:
        self.assertFalse(settings.onboarding_nudge_enabled)


if __name__ == "__main__":
    unittest.main()
