"""
Read-only report for the closed trial (docs/closed-trial.md, section 6):
how many verdicts each participant gave on their results, split by scan type.

Nothing is changed in the database. Run it where DATABASE_URL points at the
database you want to look at (for the live one: from the Railway shell of the
backend service, so the password never leaves Railway):

    python scripts/trial_report.py            # everyone who gave a verdict
    python scripts/trial_report.py a@b.com c@d.com   # only these accounts

The scan type comes from the match's scan job (a Deep scan is "serpapi-lens").
A verdict whose match was deleted along with its artwork is counted under
"unknown": the verdict survives the match, the scan type does not.

The output has e-mail addresses in it: keep it on your own screen or in the
trial tracker, never in the repository.
"""

from __future__ import annotations

import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app.models.feedback import FeedbackEntry  # noqa: E402
from app.models.match_record import MatchRecord  # noqa: E402
from app.models.scan_job import ScanJob  # noqa: E402
from app.models.user import User  # noqa: E402
from app.services.match_presentation import is_deep_scan_provider  # noqa: E402

VERDICTS = ("useful", "irrelevant", "different", "unrelated")
SCAN_TYPES = ("standard", "deep", "unknown")


def scan_type_of(provider: str | None) -> str:
    if provider is None:
        return "unknown"

    return "deep" if is_deep_scan_provider(provider) else "standard"


def build_report(
    db: Session, emails: list[str] | None = None
) -> dict[str, dict[str, dict[str, int]]]:
    """{email: {scan_type: {verdict: count}}}, only for verdicts given."""
    query = (
        select(User.email, FeedbackEntry.verdict, ScanJob.provider)
        .select_from(FeedbackEntry)
        .join(User, User.id == FeedbackEntry.user_id)
        .outerjoin(MatchRecord, MatchRecord.id == FeedbackEntry.match_id)
        .outerjoin(ScanJob, ScanJob.id == MatchRecord.scan_job_id)
        .where(
            FeedbackEntry.kind == "match_verdict",
            FeedbackEntry.verdict.is_not(None),
        )
    )

    if emails:
        query = query.where(
            User.email.in_([email.strip().lower() for email in emails])
        )

    report: dict[str, dict[str, dict[str, int]]] = defaultdict(
        lambda: defaultdict(lambda: defaultdict(int))
    )

    for email, verdict, provider in db.execute(query):
        report[email][scan_type_of(provider)][str(verdict)] += 1

    return {
        email: {kind: dict(counts) for kind, counts in kinds.items()}
        for email, kinds in report.items()
    }


def format_report(report: dict[str, dict[str, dict[str, int]]]) -> str:
    if not report:
        return "No verdicts have been given yet."

    lines = [f"{'participant':32} {'scan':9} " + " ".join(f"{v:>10}" for v in VERDICTS)]
    totals: dict[str, dict[str, int]] = {
        kind: defaultdict(int) for kind in SCAN_TYPES
    }

    for email in sorted(report):
        for kind in SCAN_TYPES:
            counts = report[email].get(kind)

            if not counts:
                continue

            for verdict, number in counts.items():
                totals[kind][verdict] += number

            lines.append(
                f"{email[:32]:32} {kind:9} "
                + " ".join(f"{counts.get(v, 0):>10}" for v in VERDICTS)
            )

    lines.append("")

    for kind in SCAN_TYPES:
        if totals[kind]:
            lines.append(
                f"{'ALL':32} {kind:9} "
                + " ".join(f"{totals[kind].get(v, 0):>10}" for v in VERDICTS)
            )

    lines.append("")
    lines.append(
        "These are the participants' own opinions of each result. Where a "
        "result looks like a real copy, ask them what they found on the page."
    )

    return "\n".join(lines)


def main() -> None:
    from app.db.session import SessionLocal

    db = SessionLocal()

    try:
        print(format_report(build_report(db, sys.argv[1:] or None)))
    finally:
        db.close()


if __name__ == "__main__":
    main()
