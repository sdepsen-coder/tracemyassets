# Runbook: when the site misbehaves

Short checklists for the owner. No secrets belong in this file or in any chat:
passwords, tokens and database URLs stay in Railway variables (see `CLAUDE.md`).
Statements about Railway come from its docs or from what we saw on 2026-10-20
and 2026-10-21; check the current docs before relying on them.

## 1. First five minutes (any problem)

1. Is it just you? Open the site in a private window. A stale session cookie
   makes pages that need the database fail while the public pages still load.
2. Railway status: https://status.railway.com . During a platform incident new
   builds (and sometimes the dashboard, API, CLI and Console) are unavailable.
   Services that are already running usually keep running.
3. Sentry (org `tracemyassets`, project `python-fastapi`): the newest issue
   usually names the cause. Look at the last line of the exception.
4. What changed last? A variable edit, a deploy or a password change is the
   likeliest cause. Undo that first.
5. Do not redeploy, restore or delete anything while you are unsure. The data
   is not at risk from waiting.

## 2. Symptom table

| Symptom | Most likely cause | First check |
| --- | --- | --- |
| Public pages load, sign-in returns 500, banner "We could not check your sign-in..." | Backend cannot log in to Postgres | Sentry: `password authentication failed` or `connection failed` |
| Everything is down | Railway incident, or the backend crashed | status.railway.com, then the backend deployment logs |
| Scans never start or emails stop | Scheduler job failing (it runs every 15 minutes) | Sentry issues from `app.services.scheduler` |
| Dashboard or Console does not open (WebSocket failed) | Railway incident, or your network | status.railway.com, then another browser |

## 3. Database password: do not change it casually

What went wrong on 2026-10-20: the Postgres password variables were edited in
Railway. Postgres reads `POSTGRES_PASSWORD` only when the database is first
created, so the real role password and the variables drifted apart and the
backend could no longer sign in.

If the password really must change (for example after it leaked):

1. Take a fresh dump first (section 5) and keep it somewhere private.
2. Know how the backend reaches the database. The backend (project
   `imaginative-wisdom`) and Postgres (project `supportive-warmth`) are in
   different Railway projects. Variable references (`${{Postgres...}}`) and the
   internal `railway.internal` address only work inside one project, so the
   backend's `DATABASE_URL` is a pasted copy of Postgres's public (TCP proxy)
   address. Do not turn Public Access off while that is so, or the backend
   loses the database. Moving both into one project would allow references and
   the internal address; that is a separate, larger change.
3. Do it at a quiet time, with Railway healthy (no open incident).
4. Change the role password inside the database (Console: `psql -U postgres -d
   railway`, then `\password postgres`), then, in this order:
   - paste the new password into the backend's `DATABASE_URL` (Variables);
   - set Postgres's own password variables to the same value, so the values
     shown in Railway are not misleading;
   - redeploy the backend.
   Between the first and last step the backend cannot sign in, so keep it short.
5. Check sign-in and Sentry.
6. If it breaks, put the previous value back; the dump is the safety net.

## 4. Watching the site

- Sentry already reports backend errors by email.
- Uptime monitor (set up 2026-10-23, UptimeRobot free tier, HTTP(s) checks):
  `https://tracemyassets.com/` (the frontend) and
  `https://tracemyassets.com/api/v1/auth/providers` (the backend, no sign-in
  needed). Alerts go to email; add the phone app or a Telegram alert so a
  night-time outage is noticed. The providers URL does not touch the database,
  so a database problem shows up in Sentry (or as sign-in errors), not here.
- Also useful to check by hand after a deploy: `/api/v1/billing/config` should
  show `"environment":"production"` and a `live_` client token.
- Spending: in the Railway workspace usage page keep a soft limit (email) and a
  hard limit (services go offline when it is reached). Set the hard limit well
  above a normal month so it only trips on a runaway bill.

## 5. Backups

- Railway Pro: scheduled backups per volume (daily, weekly, monthly). The
  Postgres volume and the backend volume (`/app/storage`, the artwork files)
  each need their own schedule.
- A restore stages a new volume and only takes effect when you press Deploy.
- Extra copy outside Railway (database only; the dump contains user data, so
  store it privately and delete old ones). The public proxy address from the
  Postgres service variables is needed from your own computer; keep it in an
  environment variable, never in chat or files:

  ```powershell
  docker run --rm -e DB_URL -v ${PWD}:/out postgres:18 sh -c 'pg_dump --no-owner --format=custom -f /out/tma-backup-DATE.dump "$DB_URL"'
  ```

- Test a restore into a throwaway local database now and then:
  `docker run -d --name tma-restore-test -e POSTGRES_PASSWORD=test -p 5433:5432 postgres:18`,
  copy the dump in, `pg_restore -U postgres -d postgres --no-owner`, list tables
  with `\dt`, then `docker rm -f tma-restore-test`.

## 6. Telling users

When the problem is on our side or at the host and lasts more than a few minutes,
say so briefly on the Support page or by email: what is affected, that it is being
worked on, and when to check again. Do not promise a fix time you do not know.

## 7. Paddle reconciliation (missed webhooks)

Paddle webhooks can be missed (a deploy at the wrong moment, an outage). The
job in `backend/app/services/paddle_reconcile.py` compares our subscriptions,
payments and refunds with Paddle's API and repairs the difference with the same
code the webhooks use. It never runs unless you turn it on, in Railway
variables of the backend (`imaginative-wisdom`):

| Variable | Meaning |
| --- | --- |
| `PADDLE_RECONCILE` | `off` (default), `report` (log what differs, change nothing) or `apply` (also repair) |
| `PADDLE_RECONCILE_INTERVAL_HOURS` | how often, default 6 |
| `PADDLE_API_KEY` | already needed for the customer portal; nothing new |

Turn it on in this order: `report` in the sandbox, read the log line
`Paddle reconciliation: ...` (it lists counts and never e-mail addresses), then
`report` in production for a day, and only then `apply`. A line with
`errors=` above 0 says which part Paddle refused (for example a query it does
not accept); the other parts still ran.

## 8. Deep scan queue

A Deep scan normally runs inside the request. With `DEEP_SCAN_QUEUE=on` (Railway
variables of the backend) the request only checks and charges the credit, then
a background worker (the scheduler already in the backend) runs the scan and
the browser polls for the result. Off by default.

| Variable | Meaning |
| --- | --- |
| `DEEP_SCAN_QUEUE` | `off` (default) or `on`. Needs `SCAN_SCHEDULER_ENABLED` not set to false; otherwise the queue stays off. |
| `DEEP_SCAN_STUCK_MINUTES` | a task still running after this long (a deploy or crash) is failed and its credit returned; default 20 |

Rules: one active Deep scan per artwork, at most 3 per user; a failed or
interrupted task always returns the credit (once); finished tasks are purged
after 30 days. Table `deep_scan_tasks` is new (no foreign keys, existing tables
untouched). To switch back, set `DEEP_SCAN_QUEUE=off`: tasks already queued are
still finished by the worker only while it is on, so wait for the queue to
empty first (`status` queued or running in `deep_scan_tasks`).

## 9. Onboarding email (off by default)
One email, once per account, to an address that signed up 24 to 72 hours ago
and has not uploaded an artwork (`services/onboarding_nudge.py`). It needs
`RESEND_API_KEY`, a confirmed address (when verification is required) and
`ONBOARDING_NUDGE=on` in the Railway backend variables. Nothing is sent
while it is off. To stop it, set the variable back to `off`; accounts that
already got the email are kept in `onboarding_nudges` and never get a second.
Check the Railway log for `Onboarding nudge sent to N account(s)`.

