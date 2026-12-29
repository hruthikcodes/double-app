# CLAUDE.md — working on NextBanyan

NextBanyan connects local businesses with influencers whose followers live nearby, issues one-time
offer codes, and tracks every verified sale. Full scope: `docs/BRIEF.md`. Progress: `docs/PLAN.md`.

**Names.** The product was called "Double" until 2026-12-29. People only ever see "NextBanyan". The old
name stays in internal identifiers, on purpose: the `double` databases and system user, `/opt/double`,
the `double-*` systemd units, `double-manage`, cookies, browser storage keys and API/column names such
as `double_fee_paise`. Renaming those would log people out or need a risky server move.

## Resuming work
1. Read this file, then `docs/PLAN.md`; continue from the first unchecked item.
2. Check "Pending manual steps" in `docs/PLAN.md` before pushing or deploying.
3. At the end of each phase: lint + tests (+ frontend build if it changed) → update `docs/PLAN.md`
   → Conventional Commit → `git push origin main` → short summary incl. manual steps for the human.

## This server is production and has 1 GB RAM
- No Docker. Postgres, Nginx and the API run natively under systemd.
- Never run the Vite dev server, a production build and pytest at the same time. Stop dev servers
  (`kill <pid>` of the process you started) when done.
- Build with `NODE_OPTIONS=--max-old-space-size=1024`. The API runs with 1 Uvicorn worker (≤ 2 allowed).
- If something is OOM-killed: say so, retry with lower concurrency (e.g. `pytest -p no:cacheprovider`,
  `npm ci --maxsockets=2`).
- **Live** at https://nextbanyan.in (IP 140.245.203.219; HTTP redirects). The services run from `/opt/double` (synced by
  `deploy/scripts/deploy.sh`), not from this checkout. Runbook: `docs/DEPLOYMENT.md`.
- Databases: `double` = **production** (services connect as the `double` system user over the local
  socket); `double_dev` = development (the checkout's `backend/.env`); `double_test` = pytest only.
  Never truncate/drop `double`; never point the checkout's `.env` at it.
- Ship a change: commit, then `deploy/scripts/deploy.sh` (pulls, migrates, restarts, builds, checks
  health). Production admin tasks: `double-manage <cli command>` (runs as `double` with the prod env).

## Local development on Windows
The checkout also runs on Windows (PowerShell or Git Bash). Keep heavy folders out of OneDrive:
`UV_PROJECT_ENVIRONMENT` can point uv's virtualenv elsewhere, and a local Postgres cluster can run on
its own port. Windows clocks tick about once a millisecond, so tests that need ordered timestamps
move the test clock between rows.

## Layout
```
backend/   FastAPI app (app/api, core, models, schemas, services, jobs), alembic/, tests/
frontend/  React 18 + Vite + TS + Tailwind v4 (src/pages, components, features, lib, styles)
deploy/    nginx/, systemd/, postgres/, scripts/ (bootstrap_server.sh, deploy.sh, backup.sh, double-manage, lib.sh)
docs/      BRIEF.md, PLAN.md, ARCHITECTURE.md, DEPLOYMENT.md
.github/   workflows/ci.yml (GitHub Actions: checks on every push/PR, manual deploy job)
```

## Commands
Backend (`cd backend`; `uv` lives in `~/.local/bin`):
- install: `uv sync`
- run API (dev): `uv run uvicorn app.main:app --port 8000`
- tests: `uv run pytest` (uses `TEST_DATABASE_URL` → `double_test`)
- lint/format: `uv run ruff check . && uv run ruff format --check .` (fix: `ruff check --fix`, `ruff format`)
- migrations: `uv run alembic revision --autogenerate -m "..."` (review the file!), `uv run alembic upgrade head`
- CLI: `uv run python -m app.cli --help` — `seed`, `create-admin`, `verify`, and
  `demo [--with-activity] [--logins-file PATH]` (idempotent; random passwords printed once and saved
  `chmod 600` outside the repo, default `~/double-demo-logins.txt`; refuses a path inside the repo)
- verification job: `uv run python -m app.jobs.verify`

Frontend (`cd frontend`):
- install: `npm ci`
- dev: `npm run dev` (proxies `/api` → `127.0.0.1:8000`)
- checks: `npm run typecheck && npm run lint`
- build: `NODE_OPTIONS=--max-old-space-size=1024 npm run build`

CI (`.github/workflows/ci.yml`): backend ruff + format check, `alembic upgrade head && alembic check`,
pytest against a PostgreSQL 16 service (no `.env` there: settings come from environment variables,
so tests must not rely on `backend/.env`), frontend typecheck + lint + build, and shellcheck of
`deploy/scripts`. Run the same checks locally before committing. Deploying from GitHub is a manual
"Run workflow" on `main` (secrets and key setup: `docs/DEPLOYMENT.md` → CI/CD).

## Conventions
- **Money is integer paise; percentages are integer basis points.** Never floats. Commission =
  `round_half_up(bill_paise * bps / 10000)` → `(bill * bps + 5000) // 10000`. All fee math lives in
  `app/services/fees.py` (`calculate_split`).
- **Time:** store UTC (`timestamptz`), display Asia/Kolkata. Use `app.core.clock.now()` (never
  `datetime.now()` directly) so tests can move the clock. Months/periods are computed in IST.
- UUID primary keys; `created_at`/`updated_at` on every table.
- Every endpoint checks **role and ownership** via dependencies in `app/api/deps.py`; add a test
  when adding an endpoint.
- Errors: raise `AppError` (or helpers in `app/core/errors.py`); the envelope is
  `{"error": {"code", "message", "details"}}`.
- Lists are paginated: `?page=&page_size=` → `{items, total, page, page_size}`.
- Every state change on deals, redemptions, payouts, invoices, verification and settings writes an
  `audit_log` row via `app/services/audit.py`. A new action needs a sentence in
  `app/services/activity.py` (`TEXT`): admins read it under Activity. A new feature also goes in
  `FEATURES` in `app/services/insights.py`, so its use is counted.
- Admins can open anyone's account (`app/core/acting.py`). Endpoints for what only the person
  themselves may do (password, phone, connected logins) take `AccountHolder`, not `CurrentUser`.
- **Launch Campaigns** (`docs/LAUNCH_CAMPAIGNS.md`): all fee maths lives in
  `app/services/launch_fees.py` and is mirrored exactly in `frontend/src/lib/launchFees.ts`; change
  both together. Booking state changes go through `app/services/launch_bookings.py` (audit rows
  there are the booking timeline). Matching weights: `app/core/launch_matching_config.py`.
- Python: typed, ruff-clean, small modules; services hold business logic, routes stay thin.
- Frontend: TanStack Query for server state, React Hook Form + Zod for forms, `formatINR` /
  `formatDateTime` from `src/lib/format.ts`, brand tokens from `src/styles/index.css` (`ink`,
  `forest`, `lime`, `mint`, `cream`, `coral`, `muted`, `line`). Mobile-first; check 360px wide.
- Git: Conventional Commits (`feat:`, `fix:`, `chore:`, `docs:`, `test:`). Never commit secrets;
  `backend/.env` is generated on the server with `chmod 600`.
