# Architecture

## Overview

| Layer | Choice | Notes |
|---|---|---|
| Web server | Nginx | Serves the built SPA with `try_files` fallback, proxies `/api` to Uvicorn, gzip, security headers |
| API | FastAPI + Pydantic v2 on Uvicorn (≤ 2 workers) | `/api/v1/*`, health at `/api/health`, docs at `/api/docs` (admin-only in production) |
| Data | PostgreSQL 16 via SQLAlchemy 2.0 (sync, psycopg 3) + Alembic | UUID keys, money in paise, percentages in bps, `timestamptz` in UTC |
| Jobs | systemd timers | Hourly verification job, nightly `pg_dump` backup |
| Frontend | React 18, Vite, TypeScript, Tailwind v4, React Router, TanStack Query, RHF + Zod | Mobile-first, brand tokens in `src/styles/index.css` |

## Backend modules

```
app/
  main.py          create_app(): middleware, error handlers, routers, docs
  core/            config (pydantic-settings), db (engine/session), errors (envelope), security,
                   clock (injectable "now"), rate limiting
  models/          SQLAlchemy models, one module per area
  schemas/         Pydantic request/response models
  services/        business logic (fees, matching, deals, codes, redemptions, verification,
                   reports, invoices, notifications, audit)
  api/             deps (auth, role + ownership guards), routes/*
  jobs/            verify.py (hourly verification), CLI entry points
```

Routes stay thin: they authenticate, authorise (role **and** ownership), call a service and
serialise the result. Services own transactions and write audit-log rows for state changes.

## Key rules

- **Fees:** `services/fees.py::calculate_split` is the only place commission and Double fees are
  computed. Campaign fee totals are recomputed in verification order so the per-campaign cap is
  deterministic.
- **Only verified redemptions count** toward earnings, fees, statements and invoices.
- **Time:** the API stores UTC; reporting periods (months, "today") are computed in Asia/Kolkata.

## Campaigns, matching and deals

- **Campaign fee terms** (`double_fee_per_bill_paise`, `double_fee_cap_paise`) and the code-expiry
  and refund-window defaults are copied from `platform_settings` when a campaign is created, so
  later settings changes never touch existing campaigns. Admin-created campaigns are `is_managed`.
- **Statuses:** `draft → active ⇄ paused → completed`, any open state → `cancelled`. Completing or
  cancelling ends accepted deals and withdraws open proposals (each with a `deal_events` row).
- **Can an offer issue codes?** `services/issuing.py` is the single answer, used by the campaign API
  now and by the public offer page in Phase 4. It returns a reason code when issuing is blocked:
  business suspended, draft, paused, not started, ended, budget reached (live commission ≥ budget),
  `max_redemptions` reached (live redemptions + unexpired outstanding codes), or the deal's own
  budget reached.
- **Matching:** `core/matching_config.py` holds the weights (40 areas / 15 city / 25 age /
  10 topic / 10 track record) and the scoring maths. Every term is clamped to 0–1, so scores are
  0–100. `services/matching.py` turns each verified, active influencer's audience shares into
  signals and a "why" sentence, e.g. *"25% of followers in Chandanagar, 8% in Miyapur · 70% in
  Hyderabad · 75% aged 18–34 · food · new to Double"*. Track record = half volume
  (verified bills / 100, capped) plus half conversion (verified bills / codes issued).
- **Deals:** `services/deals.py` is the state machine. The business (owner or admin) proposes; the
  influencer accepts, declines or counters; the business accepts a counter or withdraws; the
  business can end an accepted deal. Each step writes a `deal_events` row (the history), notifies
  the other side (owner **and** the admin running a managed campaign) and writes an audit row.
  A partial unique index allows only one open deal per influencer per campaign.
- **Offer links:** accepting generates a unique slug `<business>-x-<handle>` (`-2`, `-3`, … on
  collision). The public URL is `PUBLIC_BASE_URL/o/<slug>`.

## Codes, redemption and verification

- **Codes:** `DBL-` + 6 characters from `23456789ABCDEFGHJKMNPQRSTVWXYZ` (Crockford base32 without
  0/O, 1/I/L, U), drawn with `secrets`, retried on the (unlikely) unique-index collision. Staff can
  type them in any case, with or without the prefix or dash. A code expires after the campaign's
  `code_expiry_hours`, never later than the campaign's end.
- **Issuing** (`services/codes.py`) locks the campaign row, re-checks `services/issuing.py`, and
  enforces DB-backed limits: per IP hash (5/hour) and per deal (300/hour). These hold across both
  Uvicorn workers, unlike slowapi's in-memory limits, which are only a cheap first line. Only
  keyed HMACs of phone, IP and user agent are stored. If the campaign requires a phone, each phone
  gets one active code per deal. The page keeps the issued code in `localStorage`, so a refresh
  shows the same code.
- **Redeeming** (`services/redemptions.py`): the staff member must be assigned to an active branch.
  The code must be `issued`, unexpired, and for a campaign that includes this branch. The campaign
  must not be cancelled and the business must not be suspended. Paused and ended campaigns still
  honour codes already issued. The bill must meet `min_bill_paise`, and its number must be unused
  at the branch: numbers are normalised to upper case, and a partial unique index ignores rejected
  bills. The code row is locked `FOR UPDATE`, so a code can't be used twice.
- **Fraud flags** (`services/fraud.py`) send a redemption to `flagged` (the admin queue) instead of
  `pending`. A bill is flagged when:
  - the phone already redeemed in this campaign;
  - it was redeemed less than 60 s after issue;
  - one staff user redeemed more than 10 codes in 10 minutes;
  - the bill is more than 5× the campaign median (with at least 3 samples).
  Admins approve or reject. Approving inside the refund window makes the bill pending, and the job
  verifies it when the window closes; approving after the window verifies it at once.
- **Verification job** (`app/jobs/verify.py`, hourly via systemd, manual with
  `python -m app.jobs.verify` or Admin → Run now). It holds a Postgres advisory lock, expires old
  codes, and moves pending bills past their refund window to `verified`. It then recomputes each
  touched campaign's fees with `recompute_campaign_fees`, in this order: verified bills by
  `verified_at`, then open bills by redemption time. Because verified bills never change status,
  their fees are final, which keeps the ₹1,500 cap deterministic. Refunded and rejected bills carry
  ₹0 Double fee and count for nothing.
- **Snapshots:** each redemption stores `commission_bps` and the branch `pricing_plan` at
  redemption time, so later deal or plan changes never alter old bills.

## Auth and sessions

- Passwords: argon2id (m=19 MiB, t=2, p=1 — OWASP baseline, sized for a 1 GB server). Unknown
  emails still run a dummy verification so response timing doesn't reveal accounts.
- **Access token:** HS256 JWT (15 min) in the httpOnly cookie `double_access` (`Path=/api`,
  `SameSite=Lax`, `Secure` once HTTPS is on). Expiry is checked against `app.core.clock`.
- **Refresh token:** opaque random string in `double_refresh` (`Path=/api/v1/auth`, 30 days);
  only its SHA-256 is stored. Every refresh rotates it. Presenting a rotated token again revokes the
  whole token family (theft detection), except within a 20-second grace window that covers two
  tabs refreshing at once.
- Change/reset password revokes all refresh tokens. Password reset links are written to the API
  log in v1 (no email yet) and admins get an in-app note.
- Rate limits (slowapi, per process): signup, login, refresh, forgot/reset password; code issuing
  and redeeming get DB-backed limits too.

## Authorisation

Two layers, both required on every endpoint:
1. **Role** — dependencies in `app/api/deps.py` (`AdminUser`, `OwnerOrAdmin`, `Redeemer`, …).
2. **Ownership** — `app/services/access.py` (`business_for`, `campaign_for`, `deal_for`,
   `assert_can_redeem_at`, …): 404 if it doesn't exist, 403 if it isn't yours. Admins pass.

## Testing

`pytest` runs against the real `double_test` Postgres database: the schema is rebuilt with the
Alembic migrations at session start (so migrations are tested too), and every table except
cities/localities is truncated after each test. `app.core.clock.advance()` moves time forward.

_This document grows with each phase._
