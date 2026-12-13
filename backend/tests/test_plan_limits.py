import unittest

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.core.plan_limits import PLAN_LIMITS, get_plan_limits
from app.crud.monitoring import count_enabled_monitoring_for_user
from app.models.asset import Asset
from app.models.base import Base
from app.models.monitoring import MonitoringPreference
from app.models.user import User


class GetPlanLimitsTests(unittest.TestCase):
    def test_free_plan_excludes_daily(self) -> None:
        limits = get_plan_limits("Free")

        self.assertNotIn("daily", limits.allowed_scan_frequencies)
        self.assertIn("weekly", limits.allowed_scan_frequencies)

    def test_pro_plan_excludes_daily(self) -> None:
        limits = get_plan_limits("Pro")

        self.assertNotIn("daily", limits.allowed_scan_frequencies)
        self.assertIn("weekly", limits.allowed_scan_frequencies)
        self.assertIn("monthly", limits.allowed_scan_frequencies)

    def test_extra_plan_allows_daily(self) -> None:
        limits = get_plan_limits("Extra")

        self.assertIn("daily", limits.allowed_scan_frequencies)

    def test_unknown_plan_falls_back_to_free(self) -> None:
        limits = get_plan_limits("SomeFuturePlan")

        self.assertEqual(limits, PLAN_LIMITS["Free"])

    def test_none_falls_back_to_free(self) -> None:
        self.assertEqual(get_plan_limits(None), PLAN_LIMITS["Free"])

    def test_paid_plan_artwork_limits_match_the_pricing_page(self) -> None:
        # frontend/src/lib/plans.ts lists monitoring for up to 10 (Starter),
        # 20 (Plus), 30 (Pro) and 70 (Extra, sold as "Studio") artworks.
        self.assertEqual(get_plan_limits("Starter").max_monitored_assets, 10)
        self.assertEqual(get_plan_limits("Plus").max_monitored_assets, 20)
        self.assertEqual(get_plan_limits("Pro").max_monitored_assets, 30)
        self.assertEqual(get_plan_limits("Extra").max_monitored_assets, 70)

    def test_monthly_deep_scan_credits_match_the_pricing_page(self) -> None:
        # frontend/src/lib/plans.ts lists 15 (Starter), 30 (Plus), 60 (Pro)
        # and 150 (Extra, sold as "Studio") a month.
        self.assertEqual(get_plan_limits("Free").monthly_deep_scan_credits, 0)
        self.assertEqual(get_plan_limits("Starter").monthly_deep_scan_credits, 15)
        self.assertEqual(get_plan_limits("Plus").monthly_deep_scan_credits, 30)
        self.assertEqual(get_plan_limits("Pro").monthly_deep_scan_credits, 60)
        self.assertEqual(get_plan_limits("Extra").monthly_deep_scan_credits, 150)

    def test_manual_scans_match_the_pricing_page(self) -> None:
        self.assertEqual(get_plan_limits("Free").manual_scans_per_month, 10)
        self.assertEqual(get_plan_limits("Starter").manual_scans_per_month, 20)
        self.assertEqual(get_plan_limits("Plus").manual_scans_per_month, 30)
        self.assertEqual(get_plan_limits("Pro").manual_scans_per_month, 45)
        self.assertEqual(get_plan_limits("Extra").manual_scans_per_month, 100)

    def test_every_step_up_gives_at_least_as_much(self) -> None:
        order = ["Free", "Starter", "Plus", "Pro", "Extra"]

        for lower, higher in zip(order, order[1:]):
            a, b = get_plan_limits(lower), get_plan_limits(higher)

            self.assertGreaterEqual(b.max_monitored_assets, a.max_monitored_assets)
            self.assertGreaterEqual(b.manual_scans_per_month, a.manual_scans_per_month)
            self.assertGreaterEqual(b.monthly_deep_scan_credits, a.monthly_deep_scan_credits)

    def test_only_free_hides_the_match_source(self) -> None:
        for plan in ("Starter", "Plus", "Pro", "Extra"):
            self.assertTrue(get_plan_limits(plan).reveals_match_source)

        self.assertFalse(get_plan_limits("Free").reveals_match_source)

    def test_pro_allows_more_assets_than_free(self) -> None:
        self.assertGreater(
            get_plan_limits("Pro").max_monitored_assets,
            get_plan_limits("Free").max_monitored_assets,
        )


class CountEnabledMonitoringForUserTests(unittest.TestCase):
    def setUp(self) -> None:
        engine = create_engine("sqlite:///:memory:")
        Base.metadata.create_all(engine)

        session_factory = sessionmaker(bind=engine)
        self.db = session_factory()
        self.addCleanup(self.db.close)

        self.user = User(email="artist@example.com", hashed_password="x")
        self.other_user = User(email="other@example.com", hashed_password="x")
        self.db.add_all([self.user, self.other_user])
        self.db.flush()

        self.enabled_asset = self._asset(self.user.id, "Enabled piece")
        self.disabled_asset = self._asset(self.user.id, "Disabled piece")
        self.other_users_asset = self._asset(
            self.other_user.id, "Someone else's piece"
        )

        self.db.add(
            MonitoringPreference(
                asset_id=self.enabled_asset.id,
                enabled=True,
                scan_frequency="weekly",
            )
        )
        self.db.add(
            MonitoringPreference(
                asset_id=self.disabled_asset.id,
                enabled=False,
                scan_frequency="weekly",
            )
        )
        self.db.add(
            MonitoringPreference(
                asset_id=self.other_users_asset.id,
                enabled=True,
                scan_frequency="weekly",
            )
        )
        self.db.commit()

    def _asset(self, user_id: int, title: str) -> Asset:
        asset = Asset(
            user_id=user_id,
            title=title,
            original_url=f"{title}/original.png",
        )
        self.db.add(asset)
        self.db.flush()

        return asset

    def test_counts_only_this_users_enabled_assets(self) -> None:
        count = count_enabled_monitoring_for_user(
            self.db, user_id=self.user.id
        )

        self.assertEqual(count, 1)

    def test_exclude_asset_id_omits_that_asset(self) -> None:
        count = count_enabled_monitoring_for_user(
            self.db,
            user_id=self.user.id,
            exclude_asset_id=self.enabled_asset.id,
        )

        self.assertEqual(count, 0)

    def test_other_users_assets_never_counted(self) -> None:
        count = count_enabled_monitoring_for_user(
            self.db, user_id=self.other_user.id
        )

        self.assertEqual(count, 1)


if __name__ == "__main__":
    unittest.main()
