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

## Three ways to promote

| | For | How |
|---|---|---|
| **Local Promotions** | Cafés, restaurants, gyms, salons | One-time codes; commission on verified bills (above) |
| **Creator Promotions** | Brands booking specific creators | Hand-pick pages, send fixed offers |
| **Launch Campaigns** | Movies, car launches, cosmetics, apps, PR agencies | One brief, dozens of meme, movie, college and city pages |

Launch Campaigns: a brand sets a budget, audience and posting waves; Double recommends a page mix at
real page rates, sends fixed offers (base fee + bonus), replaces pages that decline, checks every
draft for an ad label, verifies posts, counts valid clicks and pays pages within 48 hours. Double's
fee is 20% of what the brand pays, charged only on delivered work. Details:
[`docs/LAUNCH_CAMPAIGNS.md`](docs/LAUNCH_CAMPAIGNS.md).

## Screenshots

Phone width (360 px), from the demo data (`uv run python -m app.cli demo --with-activity`).

| Customer: one-time code | Staff: link the bill | Business: find influencers |
|:---:|:---:|:---:|
| <img src="docs/screenshots/offer-code.png" width="240" alt="Offer page showing a one-time code and its QR code"> | <img src="docs/screenshots/redeem.png" width="240" alt="Redeem screen: valid code, bill number and amount, Confirm button"> | <img src="docs/screenshots/find-influencers.png" width="240" alt="Influencers ranked by a score out of 100, with the reasons"> |
| **Business: results** | **Influencer: earnings** | **Home page** |
| <img src="docs/screenshots/business-dashboard.png" width="240" alt="Business dashboard: verified bills, sales, commission owed and Double fee"> | <img src="docs/screenshots/influencer-earnings.png" width="240" alt="Influencer earnings: commission earned, paid and still to be paid"> | <img src="docs/screenshots/home.png" width="240" alt="Home page: Double helps local businesses find influencers"> |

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

More detail in [`docs/ARCHITECTURE.md`](docs/ARCHITECTURE.md).

## Local development

Requirements: Python 3.12 + [uv](https://docs.astral.sh/uv/), Node.js 22, PostgreSQL 16.

```bash
# backend
cd backend
cp .env.example .env        # fill in DATABASE_URL, TEST_DATABASE_URL, secrets
uv sync
uv run alembic upgrade head
uv run python -m app.cli seed               # cities, Hyderabad areas, platform settings
uv run python -m app.cli demo               # optional demo logins (--with-activity adds sample sales,
                                            # --launch adds a film studio and Telugu pages)
uv run uvicorn app.main:app --port 8000

# frontend (another terminal)
cd frontend
npm ci
npm run dev                 # http://localhost:5173, proxies /api to :8000
```

Tests and checks: `uv run pytest`, `uv run ruff check .` (backend); `npm run typecheck`,
`npm run lint`, `npm run build` (frontend).

## Deployment and CI

- **Live** at <http://140.245.203.219> (HTTP until a domain is connected).
- **Server:** one Oracle VM, set up once with `deploy/scripts/bootstrap_server.sh`. Updates use
  `deploy/scripts/deploy.sh` (pull → migrate → restart → build → health check). The runbook (logs,
  backups, restore, demo accounts, firewall) is [`docs/DEPLOYMENT.md`](docs/DEPLOYMENT.md).
- **CI:** GitHub Actions ([`.github/workflows/ci.yml`](.github/workflows/ci.yml)) runs on every
  push and pull request: ruff, a migration check and pytest on PostgreSQL 16; the frontend
  typecheck, lint and build; and shellcheck. To deploy from GitHub, run the workflow by hand on
  `main`. This needs four repository secrets (see `docs/DEPLOYMENT.md` → CI/CD).

## Docs

- [`docs/BRIEF.md`](docs/BRIEF.md) — product and technical brief
- [`docs/PLAN.md`](docs/PLAN.md) — build checklist
- [`docs/LAUNCH_CAMPAIGNS.md`](docs/LAUNCH_CAMPAIGNS.md) — Launch Campaigns: spec, decisions, what's next
- [`CLAUDE.md`](CLAUDE.md) — conventions and commands
