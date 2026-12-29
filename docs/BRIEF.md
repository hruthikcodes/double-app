> **The product is now called NextBanyan** (renamed on 2026-12-29). This is the original brief, kept as
> written, so it still says "Double". Offer codes and invoice numbers now start with `NXB-` instead of
> `DBL-`.

# Double — Full-Stack Build Brief for Claude Code

You are building **Double**, a complete, production-ready full-stack web app, from an empty Git repository. You are running **on the production server itself** (details in §2). Read this whole file before you write any code.

---

## 1. What Double is

Double helps **local businesses** (cafés, restaurants, salons, shops) find **influencers whose followers live nearby**, run a promotion through them, and **track every sale linked to that promotion**. Both sides see the same verified numbers.

Example: a café in **Chandanagar, Hyderabad** wants more young customers. Double suggests food influencers who have many followers in Chandanagar and nearby areas and who are aged 18–34. The café and an influencer agree on a deal. The influencer posts a Reel. Viewers tap the link in the influencer's bio, get a one-time code, and show it at the café. The café links the code to the paid bill. Double checks the bill for duplicates and refunds, then works out what each side earns.

The Double team (admins) can also run campaigns for businesses that contact them directly ("managed" campaigns), choosing and inviting the influencers for them.

### 1.1 The flow: "From a Reel to a receipt"

1. **Find a local audience.** The business sets a target city, area or areas, and age range. Double ranks influencers using the city, area and age data they share about their followers.
2. **Agree on a deal.** The business, or an admin acting for it, sends a proposal with an offer (e.g. "free coffee with lunch"), a commission % (e.g. 10%), a budget and dates. The influencer accepts, declines or counters.
3. **Share the offer.** Each accepted deal gets a public offer page with its own link, which goes in the influencer's bio. A viewer taps **Get my code** and receives a one-time code.
4. **Confirm the sale.** At checkout, café staff enter the code and link it to the paid bill (bill number and amount). Double checks for duplicates and refunds before it calculates any fees.

### 1.2 Who earns what (this must be exact)

Example bill: the customer pays the café **₹600**.

| Line | Amount |
|---|---|
| Influencer commission (10% of bill) | ₹60 |
| Double's fee (flat per verified bill) | ₹30 |
| Café keeps, before other costs | ₹510 |

- The café pays the influencer **directly**. Double does not handle that money; it only tracks what is owed and what has been paid.
- Double invoices the café **separately** for its fees.

### 1.3 How Double makes money

- **Pilot pricing (build this):** the business pays **₹30 per verified bill**, capped at **₹1,500 per campaign**. Example: 40 verified bills = ₹1,200 to Double. Once the cap is reached, later bills carry no Double fee. The bill that crosses the cap is charged only the remainder.
- **Later pricing (model it, don't build billing):** a per-branch monthly subscription that replaces the per-bill fee for that branch's campaigns. Add a `pricing_plan` on branches (`per_bill` | `subscription`) and make fee calculation respect it (subscription → ₹0 per-bill fee). Admins can switch a branch's plan. No payment gateway.
- Fee per bill and cap are **platform settings**, editable by admins and copied onto each campaign when it is created, so changing them later never changes old campaigns.

### 1.4 Value to each side (use this in marketing copy)

- **Businesses:** find influencers with a local audience; compare sales and cost per bill to see who's worth booking again.
- **Influencers:** earn commission even with a small local following; use your verified sales record to win repeat deals.

---

## 2. Environment and hard constraints

- **Server:** Oracle Cloud, `VM.Standard.E2.1.Micro`, **x86_64**, **Ubuntu 24.04**, **1 GB RAM + 4 GB swap**, 1 OCPU. You (Claude Code) are also running here, so memory is very tight.
- **User:** `ubuntu`, with passwordless `sudo`.
- **Repo:** already `git init`-ed in the current directory, with remote `origin` pointing to a private GitHub repo over SSH. The branch is `main`.
- **Network:** a public IPv4 address. Ports 80 and 443 are opened in the Oracle security list by the human. Oracle's Ubuntu image has its **own iptables rules that block everything except SSH**. You must add ACCEPT rules for 80/443 *before* the REJECT rule and save them with `netfilter-persistent`. **Do not enable UFW**; it conflicts with Oracle's rules.
- **No domain yet.** Deploy first to `http://<PUBLIC_IP>`. HTTPS comes in Phase 8 when the human gives you a domain.

**Memory rules (important):**
- **No Docker on this server.** Run PostgreSQL, Nginx and the API natively with systemd.
- Never run the frontend dev server, a production build and the test suite at the same time. Stop dev servers when you're done with them.
- Build the frontend with `NODE_OPTIONS=--max-old-space-size=1024`.
- Tune PostgreSQL for low memory (e.g. `shared_buffers=64MB`, `max_connections=20`, `work_mem=2MB`, `maintenance_work_mem=32MB`).
- Run the API with at most 2 Uvicorn workers.
- If a command is killed (OOM) or swap use climbs, say so, then retry with lower concurrency rather than giving up.

---

## 3. Tech stack (use exactly this unless something is impossible; if so, explain and pick the closest option)

**Backend**
- Python 3.12, **FastAPI**, Pydantic v2, **SQLAlchemy 2.0** (typed, async optional; sync is fine), **Alembic** migrations
- **PostgreSQL 16** (installed via apt)
- Auth: email + password, **argon2** hashing, JWT access token in an **httpOnly cookie** (SameSite=Lax; `Secure` when HTTPS is on), plus refresh-token rotation
- Rate limiting: `slowapi` (login, signup, code issuing, code redeeming)
- Settings: `pydantic-settings` from `.env`
- Tests: `pytest` + `httpx` against a real Postgres test database
- Lint/format: `ruff`
- Dependency management: `uv` (preferred) or `pip` + venv

**Frontend**
- **React 18 + Vite + TypeScript**
- **Tailwind CSS**, React Router, **TanStack Query**, React Hook Form + Zod
- `qrcode.react` for showing codes as QR codes
- Charts: `recharts` (lightweight usage only)
- Built to static files and served by Nginx

**Infra**
- **Nginx**: serves the SPA (with `try_files` fallback) and reverse-proxies `/api` to `127.0.0.1:8000`
- **systemd**: `double-api.service`, plus timers for the nightly verification job and backups
- **Certbot** (Phase 8)
- **GitHub Actions** CI (Phase 9)

---

## 4. Brand and UI

Match the Double brand:
- Colours (approximate): dark green `#0F3D2E` (primary/text), deep green `#1F5A41`, lime accent `#C5F05A`, mint `#DDEFE0`, cream background `#FAF8F3`, coral pin `#F26B5B` (sparingly).
- Clean, friendly, rounded cards, plenty of white space. Use a geometric sans font (e.g. "Plus Jakarta Sans" or "Outfit", self-hosted via `@fontsource`).
- Logo: a simple "D" mark built from two overlapping shapes (dark green + lime), with the wordmark "Double". Build it as an inline SVG component.
- **Mobile-first.** Customers and café staff will use phones. Every page must work well at 360px wide.
- Money is shown in INR with Indian digit grouping: `new Intl.NumberFormat('en-IN', { style: 'currency', currency: 'INR' })` → ₹1,500, ₹1,00,000.
- Store times in UTC and display them in **Asia/Kolkata**.
- Accessible: proper labels, focus states, contrast, keyboard navigation.

---

## 5. Roles

| Role | Who | Can do |
|---|---|---|
| `admin` | Double team | Everything. Verify influencers, manage businesses, create managed campaigns, review flagged redemptions, issue invoices, change platform settings |
| `business_owner` | Café owner | Manage business and branches, create campaigns, find and invite influencers, see reports, manage staff, record payments to influencers |
| `business_staff` | Café cashier | **Only** redeem codes at their assigned branch(es) and see today's redemptions |
| `influencer` | Creator | Manage profile and audience data, respond to proposals, get offer links, see redemptions and earnings, confirm payments received |
| Customer | Public, **no account** | Open offer page, get a one-time code |

Every endpoint must check the role **and** ownership (a business owner can only see their own business, an influencer only their own deals, and so on). Write tests for this.

---

## 6. Data model (Postgres; money in **integer paise**, percentages in **basis points**)

Never use floats for money. ₹600 = `60000` paise. 10% = `1000` bps. Commission = `round_half_up(bill_paise * bps / 10000)`.

Core tables (add timestamps `created_at`/`updated_at` everywhere; use UUID primary keys):

- **users**: email (unique, lower-cased), password_hash, full_name, phone (optional), role, is_active, last_login_at
- **cities**: name, state (seed Hyderabad, Secunderabad, Bengaluru, Chennai, Mumbai, Pune, Delhi)
- **localities**: city_id, name, optional lat/lng (seed Hyderabad areas: Chandanagar, Miyapur, Kukatpally, KPHB, Lingampally, BHEL, Madhapur, Gachibowli, Kondapur, Hitech City, Jubilee Hills, Banjara Hills, Ameerpet, Begumpet, Kompally, Dilsukhnagar, LB Nagar, Uppal, Secunderabad, Manikonda)
- **businesses**: owner_user_id, name, category (cafe, restaurant, bakery, salon, gym, retail, other), description, logo_url, gstin (optional, text), status (active/suspended)
- **branches**: business_id, name, address, locality_id, pricing_plan (`per_bill`|`subscription`), is_active
- **branch_staff**: branch_id, user_id
- **influencer_profiles**: user_id, display_name, handle (unique, slug-safe), platform (instagram, youtube, other), profile_url, niches (array: food, lifestyle, fitness, fashion, tech, family, other), follower_count, bio, avatar_url, home_city_id, verification_status (`pending`|`verified`|`rejected`), verification_note, insights_screenshot_path
- **audience_city_shares**: influencer_id, city_id, share_bps
- **audience_locality_shares**: influencer_id, locality_id, share_bps
- **audience_age_shares**: influencer_id, bracket (`13-17`,`18-24`,`25-34`,`35-44`,`45+`), share_bps
  - Validate that the shares in each group add up to ≤ 10000 bps.
- **campaigns**: business_id, created_by_user_id, is_managed (admin-run), title, offer_text (e.g. "Free coffee with lunch"), terms, target_city_id, target_locality_ids (array), target_age_brackets (array), niches (array), default_commission_bps, budget_paise (max total influencer commission), min_bill_paise (optional), max_redemptions (optional), code_expiry_hours (default 72), require_phone (bool, default false), refund_window_days (default 3), double_fee_per_bill_paise (copied from settings; default 3000), double_fee_cap_paise (copied; default 150000), starts_at, ends_at, status (`draft`|`active`|`paused`|`completed`|`cancelled`), branch_ids (the branches where codes can be redeemed)
- **deals** (campaign ↔ influencer): campaign_id, influencer_id, status (`proposed`|`countered`|`accepted`|`declined`|`withdrawn`|`ended`), commission_bps, budget_paise (optional per-influencer cap), message, slug (unique, short, e.g. `cafe-mocha-x-foodieraj`), accepted_at
- **deal_events**: deal_id, actor_user_id, type (proposed, countered, accepted, declined, withdrawn), payload JSON. This is the negotiation history.
- **offer_codes**: deal_id, code (unique), status (`issued`|`redeemed`|`expired`|`void`), issued_at, expires_at, phone_hash (HMAC, optional), ip_hash, ua_hash
- **redemptions**: code_id, deal_id, branch_id, redeemed_by_user_id, bill_number, bill_amount_paise, commission_paise, double_fee_paise, status (`pending`|`verified`|`refunded`|`rejected`|`flagged`), flag_reasons (array), verified_at, refunded_at, notes
  - Unique constraint on (branch_id, bill_number) for non-rejected redemptions.
- **influencer_payouts**: business_id, influencer_id, period (YYYY-MM), amount_paise, reference, paid_at, recorded_by, influencer_confirmed_at
- **invoices**: business_id, campaign_id (nullable), number (e.g. `DBL-2026-0001`, sequential), period, line_items JSON, subtotal_paise, tax_paise (configurable, default 0, with a note that tax setup needs an accountant), total_paise, status (`draft`|`issued`|`paid`|`void`), issued_at, paid_at
- **notifications**: user_id, type, title, body, link, read_at
- **platform_settings**: key/value (fee_per_bill_paise, fee_cap_paise, default_refund_window_days, default_code_expiry_hours)
- **audit_log**: actor_user_id, action, entity_type, entity_id, data JSON, ip

---

## 7. Feature specs

### 7.1 Public marketing site
- **Home** page based on the brand sheet: hero ("Double helps local businesses find influencers who reach the right customers. Both sides can track sales linked to each promotion."), the 4-step "From a Reel to a receipt" timeline, a "Who earns what?" receipt card (₹600 → ₹60 / ₹30 / ₹510), "For business owners" and "For influencers" sections, "How Double makes money" pricing section, and calls to action: **I'm a business** / **I'm an influencer**.
- **Pricing**, **How it works**, **Contact** ("Want us to run it for you?" lead form → stored as a lead for admins).
- Public **influencer profile** `/i/:handle`: verified sales record (campaigns completed, verified bills, areas reached, businesses worked with with their consent shown as counts only). No earnings shown publicly.

### 7.2 Auth and onboarding
- Sign up as business or influencer; log in, log out, change password, and "forgot password" (in v1, log the reset link to the server log and show admins a note; real email comes later).
- **Business onboarding:** business details → first branch (choose city + locality) → done.
- **Influencer onboarding:** profile → audience data (city %, locality %, age-bracket % with live "must add up to ≤100%" validation) → upload an insights screenshot (JPEG/PNG/WebP, ≤5 MB, stored outside the web root, served only to the owner and admins) → status **pending verification**.

### 7.3 Matching ("Find influencers")
Given a campaign's target city, localities, age brackets and niches, return verified influencers ranked by a transparent score from 0 to 100:

```
score = 40 * locality_share_in_targets
      + 15 * city_share
      + 25 * age_share_in_targets
      + 10 * niche_match (1 if any overlap else 0)
      +  10 * performance   (normalised verified-bill count & conversion from past deals, 0 for new)
```

(Shares as fractions 0–1; cap each term.) Show **why** next to each result, e.g. *"18% of followers in Chandanagar · 64% in Hyderabad · 71% aged 18–34 · food · 3 past campaigns, 112 verified bills"*. Filters: niche, minimum followers, has past campaigns. Put the weights in one config module with unit tests.

### 7.4 Campaigns and deals
- Business owner (or admin for managed campaigns) creates a campaign: offer, terms, target audience, commission, budget, min bill, max redemptions, dates, eligible branches, code expiry, refund window, whether a phone number is required.
- Invite influencers from the match list → **deal proposed** → influencer gets a notification → accept / decline / **counter** (change commission and/or budget with a message) → the business accepts the counter or withdraws. Every step is a `deal_event`. Show the full history.
- On acceptance, generate the deal's **offer link** `/o/:slug`. The influencer sees a "Copy link for bio" button and a ready-to-use caption snippet.
- A campaign auto-pauses issuing codes when commission spent reaches `budget_paise`, when `max_redemptions` is hit, or after `ends_at`.

### 7.5 Offer page and one-time codes (public, the most important mobile screen)
- `/o/:slug` shows the business, branch(es) with area, the offer, the influencer ("Shared by @handle"), terms, expiry and a big **Get my code** button.
- If `require_phone`, ask for a phone number (Indian 10-digit validation). Store only an HMAC hash. Allow one active code per phone per deal.
- Code format: `DBL-` + 6 characters from Crockford base32 with no confusable characters (no 0/O, 1/I/L). Generate with `secrets`. Retry on collision.
- Show the code large, plus a QR code, the expiry time and the instruction "Show this at checkout". Remember the issued code in `localStorage` so a refresh shows the same code rather than issuing a new one.
- Rate-limit by IP (e.g. 5 codes/hour) and per deal; store hashed IP and user-agent for fraud checks.
- If the campaign is paused, ended or out of budget, show a friendly "This offer has ended" page with no code.

### 7.6 Redemption (café staff, mobile)
- `/redeem`: staff pick their branch (or it's auto-selected if they only have one) → type or scan the code → the app shows the offer, influencer and validity → staff enter **bill number** and **bill amount** → **Confirm**.
- Validation: the code exists, is `issued`, has not expired, and belongs to a deal whose campaign includes this branch; the bill amount is ≥ `min_bill_paise`; the bill number is not already used at this branch.
- On success, the code becomes `redeemed` and a `redemption` is created as **pending**, with `commission_paise` and `double_fee_paise` calculated (fee respects the campaign cap and the branch pricing plan).
- **Flag** (still pending, but goes to the admin review queue) when: the same phone hash redeems more than once in the same campaign; the code was redeemed within 60 seconds of being issued; one staff user redeems more than N codes in 10 minutes; or the bill amount is more than 5× the campaign's median.
- Staff see "Today's redemptions" for their branch and can **mark a bill refunded** within the refund window.

### 7.7 Verification job and fee rules
- A systemd timer runs every hour (plus a command to run it manually). It moves `pending` (unflagged) redemptions older than `refund_window_days` to **verified**. Flagged ones wait for an admin to verify or reject them.
- **Only verified redemptions count** toward influencer earnings, Double fees and invoices. Refunded or rejected ones count for nothing.
- Fee calculation must be in one pure function, `calculate_split(bill_paise, commission_bps, fee_per_bill_paise, fee_cap_paise, fees_already_charged_paise, pricing_plan)` → `(commission, double_fee, business_net)`, with unit tests for:
  - ₹600 bill, 10% → ₹60 / ₹30 / ₹510
  - 40 verified bills → total Double fee ₹1,200
  - 60 verified bills → total Double fee capped at ₹1,500 (the 50th bill takes the fee to exactly ₹1,500; later bills pay ₹0)
  - a cap crossing that leaves a partial fee (e.g. cap ₹1,000 with ₹30 bills: the 34th bill pays ₹10)
  - `subscription` branch → ₹0 Double fee
  - rounding of odd amounts (₹333.33 at 10%)
- Recompute fees in verification order so the cap is applied deterministically.

### 7.8 Dashboards and reports
- **Business:** active campaigns; per campaign and per influencer: codes issued, redemptions, verified bills, total sales, commission owed, Double fee, **cost per bill** = (commission + Double fee) / verified bills, and **conversion** = verified bills / codes issued. A comparison table with a "worth booking again" highlight for the best cost-per-bill influencers. A simple chart of verified bills per day. CSV export.
- **Influencer:** deals by status, offer links, codes issued, verified bills, sales generated, commission earned, commission paid vs pending (per business), and a public profile preview.
- **Admin:** platform totals (businesses, influencers, active campaigns, verified bills, GMV, Double revenue this month), influencer verification queue (with screenshot viewer), flagged redemptions queue, leads, businesses list, campaigns list (with managed ones marked), invoices, platform settings, audit log.

### 7.9 Settlements and invoices
- **Monthly statement** per business: verified bills grouped by influencer with commission owed. The owner clicks **Record payment** (amount + reference such as a UPI ref) and the influencer clicks **Confirm received**. Show outstanding balances on both sides.
- **Double invoice:** admins generate an invoice per business per month (or per campaign) from verified redemptions' Double fees. Sequential numbering, a printable HTML page (`/invoices/:id/print`) styled like the brand receipt, and statuses draft → issued → paid. No payment gateway in v1. Mark tax handling as "configure with your accountant".

### 7.10 Notifications
In-app notifications (a bell icon with an unread count) for: new proposal, counter, accepted, declined, verification approved/rejected, flagged redemption (admin), payment recorded, invoice issued. Design it so email can be added later (Oracle Email Delivery). Don't build email now.

---

## 8. API conventions
- Everything is under `/api/v1`. Expose OpenAPI docs at `/api/docs` (admin-only in production, or disabled by a setting).
- `GET /api/health` returns `{status, db}`.
- Errors use a consistent JSON format: `{ "error": { "code", "message", "details" } }`.
- Paginate list endpoints (`?page=&page_size=`).
- Set CORS only for the app's own origin. Set security headers in Nginx.
- Write an audit log entry for every state change on deals, redemptions, payouts, invoices, verification and settings.

---

## 9. Repository layout

```
double-app/
├── CLAUDE.md                 # conventions + how to run/test/deploy (keep updated)
├── README.md                 # product summary, screenshots section, setup, architecture diagram
├── docs/
│   ├── BRIEF.md              # this file (move it here)
│   ├── PLAN.md               # phase checklist you keep updated
│   ├── ARCHITECTURE.md
│   └── DEPLOYMENT.md         # exact server setup + runbook (restart, logs, backups, restore)
├── backend/
│   ├── app/ (api/, core/, models/, schemas/, services/, jobs/)
│   ├── alembic/
│   ├── tests/
│   ├── pyproject.toml
│   └── .env.example
├── frontend/
│   ├── src/ (pages/, components/, features/, lib/, styles/)
│   ├── package.json
│   └── vite.config.ts
├── deploy/
│   ├── nginx/double.conf
│   ├── systemd/ (double-api.service, double-verify.service/.timer, double-backup.service/.timer)
│   └── scripts/ (bootstrap_server.sh, deploy.sh, backup.sh)
└── .github/workflows/ci.yml
```

`.gitignore` must exclude `.env`, `node_modules`, `dist`, `__pycache__`, `.venv`, `uploads/` and backups. **Never commit secrets.** Generate strong random secrets on the server into `backend/.env`, `chmod 600`.

---

## 10. How to work

- **Start** by moving this file to `docs/BRIEF.md` and writing `docs/PLAN.md` (phases below as checkboxes) and `CLAUDE.md`. Then commit and push.
- Work **one phase at a time**. At the end of each phase:
  1. run lint and tests (and a build if the frontend changed);
  2. update `docs/PLAN.md`;
  3. commit with a clear Conventional Commit message and `git push origin main`;
  4. print a short summary: what was built, how I can check it, and **anything I must do by hand** (e.g. in the Oracle console or GitHub).
- Then continue to the next phase. Stop and ask me only when you are truly blocked or a decision can't be undone.
- If you run out of context or the session restarts, re-read `CLAUDE.md` and `docs/PLAN.md` and continue from the first unchecked item.
- Prefer small, readable modules. Type everything. Don't leave TODO stubs in features listed here.

---

## 11. Phases

**Phase 0 — Scaffold.** Repo layout, `CLAUDE.md`, `docs/PLAN.md`, `.gitignore`, `.editorconfig`, backend project (FastAPI hello + health), frontend project (Vite + Tailwind + router + brand theme + logo), README skeleton. Install system packages needed for development: `postgresql`, `python3.12-venv`, Node.js 22 LTS (NodeSource), `nginx`, `build-essential`. Create the Postgres role and the `double` and `double_test` databases. Commit and push.

**Phase 1 — Data and auth.** All models and the first Alembic migration, settings, auth (signup/login/logout/refresh/me/change-password), role and ownership guards, seed script for cities and localities, and tests.

**Phase 2 — Profiles and onboarding.** Business, branches and staff; influencer profile, audience data and screenshot upload; admin verification endpoints. Frontend onboarding flows and the app shell (sidebar on desktop, bottom nav on mobile).

**Phase 3 — Campaigns, matching and deals.** Campaign CRUD, the matching service with explanations, proposals/counters/accept/decline/withdraw with history and notifications, and offer link generation. Frontend for all of it.

**Phase 4 — Codes and redemption.** Public offer page, code issuing (rate limits, phone hashing, localStorage), staff redeem screen, fraud flags, refunds, `calculate_split` with the full test list from §7.7, the verification job + CLI command, and auto-pause rules.

**Phase 5 — Dashboards, settlements and invoices.** Business, influencer and admin dashboards; CSV export; monthly statements; payouts with confirmation; invoices with printable page; platform settings; audit log viewer; public influencer profile.

**Phase 6 — Marketing site and polish.** Home, pricing, how it works and contact pages based on the brand sheet; empty states; loading and error states; 404 page; mobile QA at 360px; accessibility pass.

**Phase 7 — Production deployment on this server (HTTP).** Write and run `deploy/scripts/bootstrap_server.sh` (idempotent): Postgres tuning, a `double` system user (or document why the app runs as `ubuntu`), app directories (`/var/www/double` for the built frontend, `/var/lib/double/uploads`), the production `.env`, Alembic migrations, the frontend build, Nginx config (SPA fallback, `/api` proxy, gzip, `client_max_body_size 6m`, security headers), systemd units and timers (API, hourly verification, nightly `pg_dump` backup with 7-day retention), iptables rules for 80/443 (insert before Oracle's REJECT rule, `sudo netfilter-persistent save`). Write `deploy/scripts/deploy.sh` (git pull → install deps → migrate → build → restart, with a health check at the end). Seed a **demo dataset** behind a flag: one admin, a café "Café Mocha" with a branch in Chandanagar, a staff user, and 5 verified Hyderabad food/lifestyle influencers with realistic audience data. Print the demo logins once and save them to a `chmod 600` file outside the repo. Confirm `curl http://<PUBLIC_IP>/api/health` works and tell me the URL to open.

**Phase 8 — Domain and HTTPS** (start only when I give you a domain that already points to this server's IP). Update Nginx `server_name`, run `certbot --nginx -d <domain> -d www.<domain>`, set `COOKIE_SECURE=true` and the CORS origin to the domain, redirect HTTP→HTTPS, check auto-renewal (`certbot renew --dry-run`), and update `docs/DEPLOYMENT.md`.

**Phase 9 — CI/CD.** `.github/workflows/ci.yml`: backend (ruff + pytest with a Postgres service) and frontend (typecheck, lint, build) on every push and PR. Add an optional `deploy` job, run manually (`workflow_dispatch`), that SSHes into the server and runs `deploy.sh`, using repository secrets `DEPLOY_HOST`, `DEPLOY_USER` and `DEPLOY_SSH_KEY`. Tell me exactly which secrets to add and how to create a deploy-only SSH key.

---

## 12. Definition of done (end-to-end acceptance test)

Write this as an automated API test **and** check it by hand in the browser after Phase 7:

1. A business signs up and creates "Café Mocha" with a branch in **Chandanagar, Hyderabad**.
2. It creates a campaign: "Free coffee with lunch", target Chandanagar + Miyapur, ages 18–24 and 25–34, niche food, 10% commission, ₹5,000 budget, branch = Chandanagar.
3. "Find influencers" returns the seeded food influencer with the most Chandanagar followers **first**, with an explanation.
4. The business proposes; the influencer counters at 12%; the business accepts the counter → the deal is accepted and has an offer link.
5. A customer opens the offer link on a phone, gets code `DBL-XXXXXX`, and a refresh shows the same code.
6. Staff redeem it with bill `B-1001` for **₹600** → pending; commission ₹72 (12%), Double fee ₹30.
7. Trying the same code again → rejected. Using bill number `B-1001` again with a new code → rejected.
8. Another redemption is marked refunded within the window → excluded from all totals.
9. After the verification job runs (with the clock moved forward in the test), the first redemption is verified and appears in both dashboards with correct cost per bill.
10. Fee-cap behaviour from §7.7 holds for 40 and 60 bills.
11. The owner records the influencer payment; the influencer confirms; the balance is ₹0.
12. An admin generates the monthly invoice with the correct Double fee total and marks it paid.
13. A staff user cannot open the owner's reports; an influencer cannot see another influencer's deals (403).

When everything passes, give me a final summary: the live URL, demo logins file location, how to deploy updates, how to read logs (`journalctl -u double-api -f`), how to back up and restore, and a list of sensible next features (email notifications, WhatsApp sharing, Instagram API audience import, subscription billing, a payment gateway, a mobile PWA).

Begin with Phase 0.
