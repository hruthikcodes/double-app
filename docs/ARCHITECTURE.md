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

_This document grows with each phase._
