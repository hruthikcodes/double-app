# Double

**Double helps local businesses find influencers who reach the right customers. Both sides can
track sales linked to each promotion.**

A café in Chandanagar, Hyderabad wants more young customers. Double ranks food influencers by how
many of their followers live in Chandanagar and nearby and are aged 18–34. The café and an
influencer agree a deal; the influencer posts a Reel with an offer link in their bio; viewers tap
**Get my code**; café staff link the one-time code to the paid bill. Double checks the bill for
duplicates and refunds, then works out who earns what.

| Example bill: customer pays **₹600** | |
|---|---|
| Influencer commission (10%) | ₹60 |
| Double fee (flat per verified bill, capped at ₹1,500 per campaign) | ₹30 |
| Café keeps, before other costs | ₹510 |

## Screenshots

_Added after the marketing site and app screens are finished (Phase 6)._

## Architecture

```
            ┌──────────────── Oracle VM (Ubuntu 24.04, 1 GB RAM) ────────────────┐
 browser ──►│ Nginx :80/:443 ── /           → /var/www/double (React SPA, static) │
            │                └─ /api/*      → 127.0.0.1:8000 (Uvicorn, FastAPI)   │
            │                                   │                                 │
            │   systemd: double-api.service     ▼                                 │
            │            double-verify.timer   PostgreSQL 16 (localhost only)     │
            │            double-backup.timer   /var/lib/double/uploads (private)  │
            └─────────────────────────────────────────────────────────────────────┘
```

More detail in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md). Server setup and runbook:
[`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md) (Phase 7).

## Local development

Requirements: Python 3.12 + [uv](https://docs.astral.sh/uv/), Node.js 22, PostgreSQL 16.

```bash
# backend
cd backend
cp .env.example .env        # fill in DATABASE_URL, TEST_DATABASE_URL, secrets
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --port 8000

# frontend (another terminal)
cd frontend
npm ci
npm run dev                 # http://localhost:5173, proxies /api to :8000
```

Tests and checks: `uv run pytest`, `uv run ruff check .` (backend); `npm run typecheck`,
`npm run lint`, `npm run build` (frontend).

## Docs

- [`docs/BRIEF.md`](docs/BRIEF.md) — product and technical brief
- [`docs/PLAN.md`](docs/PLAN.md) — build checklist
- [`CLAUDE.md`](CLAUDE.md) — conventions and commands
