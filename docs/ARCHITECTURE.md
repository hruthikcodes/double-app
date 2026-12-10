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
