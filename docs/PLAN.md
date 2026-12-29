# NextBanyan — Build Plan

Source of truth for scope: [`docs/BRIEF.md`](BRIEF.md). This checklist is kept up to date at the
end of every phase. **Resuming after a restart:** read `CLAUDE.md`, then this file, and continue
from the first unchecked item.

## Pending manual steps (human)

- [x] **Site reachable from outside** (2026-12-11): ingress rules for TCP 80/443 added in the
      Oracle Cloud security list; first outside visit served the home page and live pricing.

- [x] **GitHub push access** works: the server pushes to `origin` with its own deploy key.

- [ ] **Deploy from GitHub (optional, after the GitHub step above).** Create a deploy-only SSH key,
      allow it to run only `deploy.sh` on the server, and add the repository secrets
      `DEPLOY_HOST`, `DEPLOY_USER`, `DEPLOY_SSH_KEY` and `DEPLOY_KNOWN_HOSTS`. Exact commands and
      values: `docs/DEPLOYMENT.md` → CI/CD.
- [ ] **Before real customers:** create your own admin (`double-manage create-admin`) and switch
      the demo accounts off (`docs/DEPLOYMENT.md` → Demo accounts).
- [ ] **Before charging for Launch Campaigns:** agree GST on the full invoice and TDS on payouts to
      pages with an accountant; decide how brands pay (advance vs. on delivery). See
      `docs/LAUNCH_CAMPAIGNS.md` → Not built yet.

- [ ] **Contact, terms, privacy and refund pages.** They don't exist yet, and Razorpay and Meta both
      check for them before approving live use. The wording is yours (or a lawyer's) to approve.
- [ ] **Optional: switch on email, WhatsApp, online payments and Instagram** (accounts and keys only
      you can create): `docs/CONNECTIONS.md`, step by step.
- [ ] **Restart the server once** (`sudo reboot`; the site is away for a minute or two): security
      updates are installed but some only take effect after a restart.
- [ ] **Public or private code?** The GitHub repository is public, so anyone can read the code. It
      holds no passwords or keys (checked, history included), but a business usually keeps it
      private: GitHub → the repository → Settings → General → Danger Zone → Change visibility.
      Pushing, the checks and deploying keep working.
- [ ] **Backups outside this server.** The nightly ones are kept on the same machine, so losing the
      machine loses them too (`docs/DEPLOYMENT.md` → Backups).

## Decisions and deviations from the brief

- Production runs from `/opt/double` as the `double` system user (not from the checkout as
  `ubuntu`): the app cannot modify its own code, and PostgreSQL uses peer authentication over the
  local socket, so production has no database password. Development moved to `double_dev`.
- HTTPS uses `certbot certonly --webroot`, not `certbot --nginx` as in the brief: the TLS config stays
  in Git (`deploy/nginx/double.conf`), so `deploy.sh` cannot overwrite certbot's edits.
- One Uvicorn worker (the brief allows up to two): exact in-memory rate limits, ~90 MB saved.
- `deploy.sh` restarts the API right after migrations and builds the frontend afterwards (the brief
  lists build before restart): old API code never runs against a new schema for ~45 s.

- Repo lives at `/home/ubuntu/projects/double-app` (the brief assumed an existing repo; none existed).
- Low-memory PostgreSQL tuning was applied in Phase 0 (not only Phase 7) because the box has 1 GB RAM:
  `/etc/postgresql/16/main/conf.d/10-double-lowmem.conf`.
- Single Postgres role `double` owns both `double` (app DB; becomes production data in Phase 7)
  and `double_test` (pytest truncates it freely).
- Per-IP limits (code issuing, login, leads) use the client IP that Uvicorn takes from
  `X-Forwarded-For`, which it trusts only from 127.0.0.1. Nginx must therefore **set** that header to
  `$remote_addr` (never append a client-supplied one), or customers could dodge the 5-codes-per-hour
  limit by sending their own header.

---

## Phase 0 — Scaffold
- [x] System packages: postgresql 16, python3.12-venv, build-essential, nginx, Node.js 22 (NodeSource), uv, iptables-persistent
- [x] Postgres role `double` + databases `double`, `double_test`; low-memory tuning
- [x] `docs/BRIEF.md`, `docs/PLAN.md`, `CLAUDE.md`, `README.md` skeleton, `.gitignore`, `.editorconfig`
- [x] Backend: uv project, FastAPI app factory, `/api/health` (`{status, db}`), settings, ruff, pytest
- [x] Frontend: Vite + React 18 + TS + Tailwind v4 + React Router + TanStack Query, brand theme, `Logo` SVG, ESLint
- [x] Lint + tests + build green; commit (push once remote exists)

## Phase 1 — Data and auth
- [x] SQLAlchemy models for every table in BRIEF §6 (+ refresh tokens, password resets, leads, invoice counters)
- [x] First Alembic migration (autogenerate + review), partial unique index on (branch_id, bill_number)
- [x] Settings via pydantic-settings; consistent error envelope; pagination helper; injectable clock
- [x] Auth: signup / login / logout / refresh (rotation + reuse detection) / me / change-password / forgot + reset (link logged)
- [x] argon2 hashing, JWT in httpOnly cookies, slowapi limits on login + signup
- [x] Role + ownership guard dependencies
- [x] Seed script: cities, Hyderabad localities, platform settings; `create-admin` CLI
- [x] Tests (auth flows, guards, seed idempotency)

## Phase 2 — Profiles and onboarding
- [x] Business + branches + staff API (owner-scoped), admin business management + branch pricing plan
- [x] Influencer profile + audience shares (≤10000 bps per group) + insights screenshot upload (private storage)
- [x] Admin verification endpoints (approve/reject + note, notifications, audit)
- [x] Notifications API (list, unread count, mark read)
- [x] Frontend: auth pages, app shell (sidebar desktop / bottom nav mobile), business + influencer onboarding, profile editing, staff management, admin verification queue
- [x] Tests (ownership, validation, upload rules) — 80 backend tests green
- [x] Admin: businesses list, suspend/reactivate, per-branch pricing plan, set up a business for managed campaigns

## Phase 3 — Campaigns, matching and deals
- [x] Campaign CRUD (owner + admin managed), fee settings copied at creation, status transitions
- [x] Matching service (weights in one config module) + explanations + filters + unit tests
- [x] Deals: propose / counter / accept / decline / withdraw / end with `deal_events`, notifications, audit
- [x] Offer slug generation on acceptance
- [x] Frontend: campaign list/create/detail, find influencers, deal pages with history, influencer deal inbox, copy link + caption
- [x] Tests — 109 backend tests green (campaigns, matching ranking/explanations/filters, deal flow + access)

## Phase 4 — Codes and redemption
- [x] `calculate_split` pure function + full §7.7 test list; campaign fee recompute in verification order
- [x] Public offer API + page `/o/:slug`, code issuing (Crockford alphabet, collision retry, phone HMAC, IP/UA hashes, rate limits, localStorage)
- [x] Auto-pause rules (budget, max redemptions, ends_at) + "offer has ended" page
- [x] Staff redeem flow `/redeem` (lookup, validate, confirm), duplicate checks, fraud flags, refunds, today's list
- [x] Verification job (`python -m app.jobs.verify`) + admin verify/reject flagged
- [x] Tests — 144 backend tests green (§7.7 fee list, codes, limits, redemption, flags, refunds, job, review)

## Phase 5 — Dashboards, settlements and invoices
- [x] Business reports (per campaign / per influencer, cost per bill, conversion, worth-booking-again, daily chart, CSV)
- [x] Influencer dashboard (deals, links, earnings paid vs pending per business)
- [x] Admin dashboard (totals, queues, leads, businesses, campaigns, invoices, settings, audit log)
- [x] Monthly statements, payouts (record + confirm), balances
- [x] Invoices (generate per month / per campaign, sequential numbers, issue / paid / void, printable page)
- [x] Platform settings editor; public influencer profile `/i/:handle`
- [x] End-to-end acceptance test (BRIEF §12) passing — `backend/tests/test_acceptance.py`
- [x] §12 walked through in a real browser (headless Chromium at 360px) on a throwaway copy of the
      stack (own database, same build): sign-up → onboarding → cashier → campaign → @foodieraj
      ranked first → propose → counter 12% → accept → code survives refresh → redeem B-1001 ₹600
      (₹72 + ₹30) → used code and reused bill rejected → refund → verification → dashboards
      (cost per bill ₹102) → payment recorded and confirmed (₹0 left) → invoice DBL-2026-0001 ₹30
      issued and paid → staff and other influencer get 403. All pass with no console errors or
      5xx responses; the fee cap (step 10) is covered by the API tests. Not run on production, so
      the live database and its invoice numbering stay clean.
- [x] Tests — 158 backend tests green (reports, CSV, settlements, invoices, settings, audit, leads, public profile)

## Phase 6 — Marketing site and polish
- [x] Home, Pricing, How it works, Contact (lead form → admin Leads + notification); prices come
      live from `GET /api/v1/public/pricing`, so the site always matches what new campaigns pay
- [x] Empty / loading / error states, 404; app-wide error boundary ("NextBanyan has been updated" +
      reload when a deploy removed an old chunk); a page title on every screen
- [x] Mobile QA at 360px, accessibility pass — 37 pages checked with Playwright + axe-core
      (WCAG 2 A/AA): no horizontal overflow, no squeezed text, no violations. Fixed: grid blowout
      from long URLs, label-in-name on the account button, `dl` markup, keyboard-reachable scroll
      regions, the cashier's "Today's redemptions" rows. Flows checked in the browser: mobile menu,
      lead form, code survives a refresh, staff redeem (lower case, no prefix), error + retry,
      stale deploy, new owner → onboarding
- [x] Demo dataset command (used by Phase 7): `python -m app.cli demo [--with-activity]` — admin,
      Café Mocha + Chandanagar branch, cashier, 5 verified Hyderabad influencers; logins printed once
      and saved `chmod 600` outside the repo
- [x] README screenshots (`docs/screenshots/`); ruff + 163 backend tests + typecheck/lint/build green

## Phase 7 — Production deployment (HTTP)
- [x] `deploy/scripts/bootstrap_server.sh` (idempotent) + run — live at http://140.245.203.219
- [x] `double` system user, directories (`/opt/double`, `/var/www/double`, `/var/lib/double/uploads`,
      `/var/backups/double`), production `.env` (new secrets, `double:double` 600), migrations, build
- [x] Nginx (SPA fallback, `/api` proxy, gzip, 6 MB bodies, CSP + security headers, JSON errors for
      413/429/502-504, 20 r/s per IP on `/api`), systemd API service (1 worker, sandboxed), hourly
      verify timer, nightly backup timer (7 days)
- [x] iptables 80/443 before REJECT + `netfilter-persistent save`
- [x] `deploy.sh` (pull → deps → migrate → restart → build → publish → health check), `backup.sh`,
      `double-manage`; demo accounts via `--demo`; logins in `~/double-demo-logins.txt` (600)
- [x] Health OK through Nginx; backup restored into a scratch DB with identical counts; 31 pages
      smoke-tested in a browser through Nginx for every role (no console errors, no CSP
      violations); `docs/DEPLOYMENT.md`. The VM cannot reach its own public IP, so the outside
      check is the human's (see Pending manual steps)

## Phase 8 — Domain and HTTPS
- [x] Live at https://nextbanyan.in (2026-12-29): Let's Encrypt certificate for the domain and `www`;
      HTTP, `www` and the bare IP redirect there; `COOKIE_SECURE=true`, public URL and CORS origin
- [x] `certbot renew --dry-run` passes; `deploy.sh` and `bootstrap_server.sh` check health over HTTPS; docs

## Phase 9 — CI/CD
- [x] `.github/workflows/ci.yml` on every push and PR: backend (ruff lint + format,
      `alembic upgrade head` + `alembic check`, pytest on a PostgreSQL 16 service), frontend
      (`npm ci`, typecheck, lint, build), shellcheck of `deploy/scripts`. Checked here: YAML
      structure, every `run:` script through shellcheck, and the backend steps in a clean copy
      without `.env` (all pass). It first runs on GitHub once the repo is connected
- [x] Manual `deploy` job (Actions → CI → Run workflow on `main`, after the checks): SSH with a
      deploy-only key restricted to `deploy.sh` (forced command); secrets `DEPLOY_HOST`,
      `DEPLOY_USER`, `DEPLOY_SSH_KEY`, optional `DEPLOY_KNOWN_HOSTS` (host-key pin); a push never
      cancels a running deploy. Setup steps: `docs/DEPLOYMENT.md` → CI/CD

## Phase 10 — Launch Campaigns (LocalPulse document)
Spec, decisions and what's deferred: [`LAUNCH_CAMPAIGNS.md`](LAUNCH_CAMPAIGNS.md).
- [x] Creator ecosystem: page types, languages, content rating, reach, shares, rate card, UPI ID;
      brand and agency business categories; Telangana and Andhra Pradesh cities
- [x] Ownership check: `BANYAN-XXXXXX` bio code confirmed by an admin; handle change clears it,
      account-type change sends a verified page back for review
- [x] Planner: industry playbooks, wave templates (one drop, movie release, product launch),
      targeting, page mix per wave, live money box, offer preview; "Recommend a mix" at real page
      rates within budget; 20% fee (setting) on delivered work
- [x] Matching: geography, age, reach (log), engagement, delivery record, price; confirmed reach
      replaces self-reported after two posts; reasons for every score
- [x] Offers: launch with declarations, fixed offers to the best pages, 24-hour expiry (setting),
      automatic replacement on decline/expiry, hand-picked invites, saved groups for rebooking
- [x] Content: drafts with images or a link, ad-label check near the start of the caption, brand
      approval or changes, posting windows with reminders, post link, NextBanyan verifies
- [x] Results: tracking links with UTM tags, valid-click rules, suspicious-click holds,
      brand-confirmed conversions, insights with screenshot and outlier flag, brand dashboard
- [x] Money: base fee due 48 hours after verification, bonuses after results, payouts recorded by
      NextBanyan and confirmed by pages, campaign ledger (funding and refunds), disputes
- [x] Admin Launch queue, launch tiles on the overview, hourly job also handles offers, bonuses and
      reminders; Nginx routes `/r/*` and allows 4 × 5 MB draft uploads on that one endpoint
- [x] Public `/launch` page with the brief's calculator and offer preview; home page shows the three
      products; demo: `demo --launch [--with-activity]`
- [x] Tests: fees against the brief's numbers, matching, planning, the whole booking lifecycle,
      tracking, results, queue, earnings and demo (backend green); frontend typecheck, lint, build
- Meme designer marketplace (§7③), Instagram API, payment gateway, Launch invoices: moved to Phase 11

## Phase 11 — NextBanyan: new name, remaining features, security review
- [x] Product renamed from Double to **NextBanyan** everywhere people see it: site, app, messages,
      invoices, exports, docs; new logo mark and tab icon. New prefixes: offer codes and invoices
      `NXB-`, bio codes `BANYAN-` (a migration moves stored codes; old `DBL-` codes still redeem).
      Internal names stay `double` (see `CLAUDE.md` → Names)
- [x] Launch Campaign invoices: finished work and bonuses charged once, fee always adds up, tax set
      aside before refunds, paid automatically from the payments recorded on the campaign
- [x] Meme designer marketplace (§7③): designer accounts with a checked portfolio, design lines in
      campaigns, approval pays the designer, pages can post the approved design, separate earnings
- [x] Uploaded images lose hidden data such as the GPS position before they're stored
- [x] Email and WhatsApp updates, off until set up (`CONNECTIONS.md`): confirmed addresses, numbers
      linked by a code, grouped messages, one-tap unsubscribe and STOP, reset links by email
- [x] Online payments with Razorpay, off until the keys are set (`CONNECTIONS.md`): invoices and
      campaign advances on Razorpay's own page, booked once, with test mode and refund notices
- [x] Instagram connection, off until the Meta app is set up (`CONNECTIONS.md`): logging in proves who
      runs a page; followers and post results are read daily; disconnect and data deletion
- [x] Security review from top to bottom, with fixes: password guessing and login floods, easy
      passwords, old sessions and reset links; row locks wherever money or limits are involved;
      verified pages that swap their handle or numbers; click floods; formulas in CSV exports; login
      redirects; browser security headers; pinned API-docs scripts. Dependency scans are clean; ports,
      file rights, secrets and Git history checked. What only the owner can do is listed above
- [x] Admin approvals only count for what was on the admin's screen, so a page can't swap its handle
      or numbers just before the button is pressed
- [x] GitHub's checks pass; they had failed since Phase 9 on one test that depended on the
      database's language. Failing tests now show on the run's summary page
- [x] Live on nextbanyan.in (2026-12-29, `ccd1722`), after a fresh backup; pages, headers, log and
      database version checked

## Phase 12 — Admins see and do everything
- [x] Accounts: everyone who can log in, with their devices; change details, disable, sign out, create
      a password link, message one person or many, add accounts (admins too), delete unused ones.
      An admin can open anyone's account and use it as they would, for up to an hour
- [x] Activity: everything anyone does, in plain words, with what changed; filters, search, download.
      It replaces the audit log page
- [x] Every record on its own list: codes, bills, deals and bookings. Bills can be corrected or
      cancelled after they were verified, codes can be cancelled
- [x] One page per business (details, branches, staff, plans, campaigns, results, money, activity)
      and per creator (checks, work, earnings, activity)
- [x] Money: every payment in one list, who still owes what, online payments and refunds. A payment
      recorded by mistake can be undone; both sides are told
- [x] Insights: twelve figures over time, who does best, and how much each feature is used
- [x] System: the hourly job, backups, disk, memory and connections; admins get a notice when
      something stops working
- [x] Cities and areas can be added, renamed and removed; a deploy no longer brings removed ones back
- [x] Live on nextbanyan.in (2026-12-29); demo accounts there switched off
