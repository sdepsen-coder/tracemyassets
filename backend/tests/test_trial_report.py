import sys
import unittest
from pathlib import Path

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

import trial_report  # noqa: E402
from app.models.asset import Asset  # noqa: E402
from app.models.base import Base  # noqa: E402
from app.models.feedback import FeedbackEntry  # noqa: E402
from app.models.match_record import MatchRecord  # noqa: E402
from app.models.scan_job import ScanJob  # noqa: E402
from app.models.user import User  # noqa: E402


class TrialReportTests(unittest.TestCase):
    def setUp(self):
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)
        self.db = sessionmaker(bind=engine)()
        self.addCleanup(self.db.close)

        self.ann = self._user("ann@example.com")
        self.bob = self._user("bob@example.com")
        asset = Asset(user_id=self.ann.id, title="a", original_url="x")
        self.db.add(asset)
        self.db.flush()
        self.standard = self._match(asset.id, "google-vision")
        self.deep = self._match(asset.id, "serpapi-lens")
        self.db.commit()

    def _user(self, email):
        user = User(email=email, hashed_password="x")
        self.db.add(user)
        self.db.flush()
        return user

    def _match(self, asset_id, provider):
        job = ScanJob(asset_id=asset_id, provider=provider, status="completed")
        self.db.add(job)
        self.db.flush()
        match = MatchRecord(
            asset_id=asset_id, scan_job_id=job.id, source_name="s"
        )
        self.db.add(match)
        self.db.flush()
        return match

    def _verdict(self, user, match_id, verdict, kind="match_verdict"):
        self.db.add(
            FeedbackEntry(
                user_id=user.id, kind=kind, match_id=match_id, verdict=verdict
            )
        )
        self.db.commit()

    def test_counts_are_split_by_person_scan_type_and_verdict(self):
        self._verdict(self.ann, self.standard.id, "useful")
        self._verdict(self.ann, self.deep.id, "useful")
        self._verdict(self.bob, self.deep.id, "unrelated")

        report = trial_report.build_report(self.db)

        self.assertEqual(report["ann@example.com"]["standard"], {"useful": 1})
        self.assertEqual(report["ann@example.com"]["deep"], {"useful": 1})
        self.assertEqual(report["bob@example.com"]["deep"], {"unrelated": 1})

    def test_a_verdict_whose_match_was_deleted_counts_as_unknown(self):
        self._verdict(self.ann, 99999, "different")

        report = trial_report.build_report(self.db)

        self.assertEqual(report["ann@example.com"]["unknown"], {"different": 1})

    def test_other_feedback_kinds_are_ignored(self):
        self._verdict(self.ann, None, None, kind="general")

        self.assertEqual(trial_report.build_report(self.db), {})

    def test_it_can_be_limited_to_some_accounts(self):
        self._verdict(self.ann, self.standard.id, "useful")
        self._verdict(self.bob, self.deep.id, "useful")

        report = trial_report.build_report(self.db, ["BOB@example.com "])

        self.assertEqual(list(report), ["bob@example.com"])

    def test_it_only_reads(self):
        self._verdict(self.ann, self.standard.id, "useful")
        before = self.db.query(FeedbackEntry).count()

        trial_report.format_report(trial_report.build_report(self.db))

        self.assertEqual(self.db.query(FeedbackEntry).count(), before)
        self.assertFalse(self.db.new or self.db.dirty or self.db.deleted)

    def test_the_text_has_totals_and_the_caveat(self):
        self._verdict(self.ann, self.standard.id, "useful")
        self._verdict(self.bob, self.standard.id, "useful")

        text = trial_report.format_report(trial_report.build_report(self.db))

        self.assertIn("ann@example.com", text)
        self.assertIn("ALL", text)
        self.assertIn("own opinions", text)
        self.assertEqual(
            trial_report.format_report({}), "No verdicts have been given yet."
        )


if __name__ == "__main__":
    unittest.main()
