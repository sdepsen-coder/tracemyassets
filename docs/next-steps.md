# Next steps (handoff, 2026-10-18; status refreshed 2026-12-11)

Plan agreed with the owner. Work top to bottom. Reply to the owner in
Turkish; write everything in the repo in English. Do not invent numbers,
testimonials or capabilities. Every claim on the site must be backed by a
test or a real result.

## A. Launch blockers (closed, recorded 2026-10-31)
- Done: Postgres daily and weekly backups on, restore test passed.
- Done: Paddle live (`PADDLE_ENVIRONMENT=production`), a real purchase and
  refund went through, `/refunds` notice updated.
- Done: Postgres, Resend and SerpApi keys rotated.
- Optional: check "TraceMyAssets" in the UK IPO trademark search.

## Status on 2026-12-11
- A and B are done (B item 3 is Table 2 in `docs/test-results.md`, which
  measures verification and deliberately claims no catch rate per scan type).
- D engineering items are done and merged, all **off by default**:
  Vision error handling (live), similar images when no copy is confirmed
  (live), Paddle reconciliation and the Deep scan queue (merged, switched on
  by Railway variables only, see `docs/runbook.md` sections 7 and 8).
- Nothing left in this file can be done without the owner: C needs real users
  and real scans, and AI-polished letters need a paid Claude API key.

### Switching the new features on (owner, Railway backend variables)
| Order | Variable | First value | Check before the next step |
| --- | --- | --- | --- |
| 1 | `PADDLE_RECONCILE` | `report` (sandbox first) | log line `Paddle reconciliation: ...` with `errors=0` |
| 2 | `PADDLE_RECONCILE` | `report` in production for a day | differences are real, not noise |
| 3 | `PADDLE_RECONCILE` | `apply` | next run shows 0 differences |
| 4 | `DEEP_SCAN_QUEUE` | `on` | one own Deep scan finishes and shows its result |

## B. Copy and honesty work (done, kept for reference)
Goal: the landing page explains the product honestly and sells the
monitoring, not only the watermark. Files: `frontend/src/components/landing/
LandingPage.tsx`, `frontend/src/app/pricing/page.tsx`, `help/page.tsx`.

1. Message: keep the headline "Someone is using your art. Find out where."
   Add a line below it that says the product watches the web for you and
   emails you (like Google Alerts for images). Check that email alerts really
   work before promising them.
2. Audience strip: one line naming illustrators, photographers, designers,
   Etsy sellers and digital creators. Keep "artwork" as the main word.
3. Standard vs Deep scan: a short comparison table (same image, resized,
   cropped, recoloured). Fill it ONLY from real test results: run both scans
   on test images (the fake provider is not enough; use the real scan
   pipeline's verification code on edited copies) and record what each
   catches. Say what Standard and Deep search differently.
4. "How the invisible mark works": plain-language explanation plus an FAQ of
   what survives and what does not (PNG vs JPEG, resizing, recompression,
   cropping, screenshots). Write a robustness test first
   (`backend/tests/`, based on `check_watermark.py`), run it, and publish
   exactly what it shows, including the failures.
5. "What we cannot see" box: only public web pages that a search engine
   indexes. Private groups, closed apps and some social networks are out of
   scope. A match is a possible match, never proof of theft.
6. Wording: say "copies" and "unlicensed use", not "stolen". Mild urgency is
   fine ("Find copies before they spread"), no fear claims.
7. Keep the "Illustration with generated artwork — not a real result" note
   until a real example replaces it (see C).

Definition of done: backend tests, `tsc`, `next build` pass; the pages
render at phone width; no number or claim without a source in the repo.

## C. Proof (needs real users)
- Run a real scan on the owner's own artwork (or an artist who agrees in
  writing) and replace the illustration with the real result screen.
- Small closed beta: 5 to 10 artists with free Deep-scan credits; collect
  feedback and written permission before quoting anyone.
- Counters such as "artworks protected" only from the database and only when
  the number is meaningful.
- Reviews (Trustpilot or similar) only real ones.

## D. Later
- Done: use-case pages (`/for/...`) for SEO.
- Case studies from beta users.
- Done: guide pages for "my art was copied, what now" (`/guides`); add more only from real questions.
- Done: Paddle periodic reconciliation, Deep-scan job queue (off by default).
- AI-polished complaint letters (backend calls the Claude API; never from
  the browser).
- Not now: a decision-model vendor (Jev from TypeSafe AI) for classification.
  Revisit after launch if a decision step is measurably slow or costly.

## Next, when the owner decides
1. Closed trial with 5 to 10 artists: follow `docs/closed-trial.md` (the owner
   sends every invitation).
2. Real Standard and Deep scans on the owner's own artwork, then record the
   results next to Table 2 and replace illustrations with real result screens.
3. AI-polished complaint letters: needs a paid Claude API key in Railway and
   the owner's go-ahead for the cost.

## How to start in Claude Code
Open the Code tab, Environment: Local, folder = this repo. Start in Plan
mode with: "Read CLAUDE.md and docs/next-steps.md, then plan the next step."
