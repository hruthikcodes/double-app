# Architecture

## Overview

| Layer | Choice | Notes |
|---|---|---|
| Web server | Nginx | Serves the built SPA with `try_files` fallback, proxies `/api` to Uvicorn, gzip, security headers |
| API | FastAPI + Pydantic v2 on Uvicorn (1 worker as user `double`, systemd-sandboxed) | `/api/v1/*`, health at `/api/health`, docs at `/api/docs` (admin-only in production) |
| Data | PostgreSQL 16 via SQLAlchemy 2.0 (sync, psycopg 3) + Alembic | UUID keys, money in paise, percentages in bps, `timestamptz` in UTC |
| Jobs | systemd timers | Hourly verification job, nightly `pg_dump` backup (7 days); runbook in `docs/DEPLOYMENT.md` |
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
  jobs/            verify.py (hourly verification), deliver.py (updates by email and WhatsApp)
```

Routes stay thin: they authenticate, authorise (role **and** ownership), call a service and
serialise the result. Services own transactions and write audit-log rows for state changes.

## Key rules

- **Fees:** `services/fees.py::calculate_split` is the only place commission and NextBanyan fees are
  computed. Campaign fee totals are recomputed in verification order so the per-campaign cap is
  deterministic.
- **Only verified redemptions count** toward earnings, fees, statements and invoices.
- **Uploads** (`core/storage.py`, `core/images.py`): JPEG, PNG or WebP by content, not by name.
  Hidden data (GPS position, camera, thumbnails, anything after the picture) is removed before the
  file is stored; only the pixels, colour profile and orientation stay. The API serves each file
  after checking who asks.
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
  Hyderabad · 75% aged 18–34 · food · new to NextBanyan"*. Track record = half volume
  (verified bills / 100, capped) plus half conversion (verified bills / codes issued).
- **Deals:** `services/deals.py` is the state machine. The business (owner or admin) proposes; the
  influencer accepts, declines or counters; the business accepts a counter or withdraws; the
  business can end an accepted deal. Each step writes a `deal_events` row (the history), notifies
  the other side (owner **and** the admin running a managed campaign) and writes an audit row.
  A partial unique index allows only one open deal per influencer per campaign.
- **Offer links:** accepting generates a unique slug `<business>-x-<handle>` (`-2`, `-3`, … on
  collision). The public URL is `PUBLIC_BASE_URL/o/<slug>`.

## Codes, redemption and verification

- **Codes:** `NXB-` + 6 characters from `23456789ABCDEFGHJKMNPQRSTVWXYZ` (Crockford base32 without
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
  ₹0 NextBanyan fee and count for nothing.
- **Snapshots:** each redemption stores `commission_bps` and the branch `pricing_plan` at
  redemption time, so later deal or plan changes never alter old bills.

## Reports, settlements and invoices

- **One rule for money:** only `verified` redemptions count toward sales, commission, NextBanyan fees,
  statements and invoices. Pending and flagged bills are shown as "pending"; refunded and rejected
  bills count for nothing.
- **Reports** (`services/reports.py`) aggregate per deal in SQL (`count() FILTER`, `sum() FILTER`),
  then roll up per campaign and per influencer:
  - cost per bill = (commission + NextBanyan fee) ÷ verified bills, rounded half-up to the paisa;
  - conversion = verified bills ÷ codes issued, in basis points.
  "Worth booking again" marks the cheapest third (at least one) of the influencers with at least
  3 verified bills. The daily series groups verified bills by their India-time sale date and fills
  missing days with zero. The CSV export (UTF-8 with BOM, rupees with 2 decimals) shows commission and
  fee only for verified rows.
- **Statements and payouts** (`services/settlements.py`): a monthly statement covers bills
  *verified* in that India-time month, grouped by influencer. Balances are cumulative: earned
  (verified commission) minus paid (recorded payouts), per business–influencer pair. The business
  pays the influencer directly. The owner records the payment (amount, reference, month) and the
  influencer confirms it. Both steps are audited and notify the other side.
- **Invoices** (`services/invoices.py`, admin only):
  - A draft collects the not-yet-invoiced verified redemptions of a business for a month and/or a
    campaign, one line per campaign, and stamps `invoice_id` on them so no bill is invoiced twice.
  - Drafts carry a temporary `DRAFT-…` number. Issuing assigns the gap-free sequential number
    `NXB-YYYY-NNNN` from the row-locked `invoice_counters` table and notifies the owner.
  - Statuses run draft → issued → paid; void releases the invoice's bills for re-invoicing.
  - Launch Campaign invoices (`launch_campaign_id` set) share the numbering and statuses; what goes on
    them and when they count as paid is in `services/launch_invoices.py` (see `LAUNCH_CAMPAIGNS.md`).
  - Tax uses the `invoice_tax_bps` setting (default 0%, "configure with your accountant").
  - `/invoices/:id/print` renders the brand-receipt layout for Print → Save as PDF. Owners never
    see drafts.
- **Platform settings** (fee per bill, fee cap, default refund window and code expiry, invoice tax)
  are edited by admins and audited. Fee settings are copied onto each campaign at creation, so a
  change never alters existing campaigns.
- **Public profile** `/i/:handle` shows counts only: campaigns completed, verified bills, areas
  reached and businesses worked with. Earnings are never shown. Unverified profiles are visible
  only to their owner and admins.

## Public site, resilience and demo data

- **Marketing pages** (`/`, `/pricing`, `/how-it-works`, `/contact`) live in
  `frontend/src/pages/marketing` and share blocks from `features/marketing/blocks.tsx` (timeline,
  receipt card, CTAs). Prices come from `GET /api/v1/public/pricing` (the current platform
  settings, pilot defaults as fallback), so the site never disagrees with what new campaigns pay.
- **Leads:** the contact form posts `POST /api/v1/leads` (5/hour per IP); admins get a notification
  and work the lead under Admin → Enquiries.
- **Failure handling:** `ErrorBoundary` wraps the app. A failed lazy-chunk import (a tab left open
  across a deploy) shows "NextBanyan has been updated" with a reload button; any other render error
  shows a short apology and a way home. Query errors render inline through `QueryState` with
  "Try again". Server errors are retried twice with backoff first; 4xx responses never are.
- **Page titles:** every screen sets `document.title` via `useDocumentTitle` (the app shell uses
  the matching nav label).
- **Demo data:** `app/services/demo.py` (`python -m app.cli demo`) creates an admin, Café Mocha
  with a Chandanagar branch, a cashier and five verified Hyderabad influencers, idempotently.
  Passwords are random, printed once and written `chmod 600` outside the repo. `--with-activity`
  adds a live campaign with negotiated deals, codes and bills in every state (verified, pending,
  refunded, flagged), recomputed fees and a confirmed payment, all dated in the past. It is for
  screenshots and QA, not production.

## Launch Campaigns

A brand, agency or production house books many pages through one campaign
(`docs/LAUNCH_CAMPAIGNS.md` has the product side). Code: `models/launch.py`,
`services/launch_*.py`, `api/routes/launch.py`, `api/routes/tracking.py`.

- **Model.** `launch_campaigns` → `launch_waves` (posting windows) → `launch_lines` (page type ×
  pages × base × bonus per wave) → `launch_bookings` (one page in one wave; unique per wave, so a
  page is never asked twice for the same wave) → `launch_submissions` (drafts), `launch_clicks`
  (tracking-link visits, hashed), `launch_payouts` (base and bonus, one each). Brand money is in
  `launch_ledger` (funding, refunds); saved pages in `page_groups`. A line of meme designers uses the
  same tables (`is_design`): its bookings end when the brand approves the design, and a page's draft
  points to the design it uses (`launch_submissions.design_id`). Designers' samples are in
  `portfolio_images`: private until the team verifies the designer, public after.
- **Money** (`services/launch_fees.py`, mirrored in `frontend/src/lib/launchFees.ts`): NextBanyan's fee
  is `fee_bps` of what the brand pays, so `fee = creator × bps / (10000 − bps)`, half up. The plan's
  cap is quoted; the brand owes only earned work (verified base + earned bonuses) plus the fee on
  it. `fee_bps` and `offer_expiry_hours` are copied from settings at creation.
- **Booking states** (`services/launch_bookings.py`): offered → accepted → submitted ⇄
  changes_requested → approved → published → verified → completed; declined, expired and withdrawn
  free the slot (decline/expiry refill it automatically); cancelled (admin, or campaign cancelled
  before posting) frees it too. Every step notifies the other side and writes an audit row; the
  booking's timeline is read back from the audit log.
- **Who acts.** Pages accept, send drafts, post and send insights. The brand (or the admin running a
  managed campaign) approves drafts, confirms conversions and plans. Only admins verify posts,
  confirm insights, decide held bonuses, record payouts and ledger entries, cancel bookings and
  resolve disputes. Access: `access.launch_campaign_for`, `access.booking_for`.
- **Clicks** (`services/launch_tracking.py`): `/r/<code>` (Nginx/Vite forward to
  `/api/v1/r/<code>`) records the visit and redirects with UTM tags. Valid = post live, not a bot,
  first visit from that visitor in 24 h, not a burst from one IP. `click_flags` holds bonuses with
  suspicious patterns.
- **Jobs.** The hourly verification job also runs `expire_offers`, `settle_due_bonuses` and
  `send_window_reminders`.
- **Reports** (`services/launch_reports.py`): campaign dashboard, admin queue, page earnings.

## Updates by email and WhatsApp

Every notification is a row people see in the app. `update_channels` says where else someone wants
them (`services/updates.py`): email after they confirm the address with a signed link, WhatsApp
after they send our number a one-time code from their phone, which proves it's theirs. "STOP" by
WhatsApp and the one-click unsubscribe in every email turn them off.

`jobs/deliver.py` runs in a thread of the API once a minute, only when a service is configured. It
sends each person one message with everything new and unread since `sent_until`: at most one email in
10 minutes and one WhatsApp in 30, and WhatsApp only for what needs an answer or is about money.
The channel's row is locked while sending, so nothing goes out twice. A refused address is retried
with growing pauses; when the service itself fails, everyone waits a minute and the admin sees the
error under System → Connections. Web addresses inside other people's words are left out.
Setting the services up: [`CONNECTIONS.md`](CONNECTIONS.md).

## Online payments

`services/payments.py` opens a Razorpay payment page for an invoice or an advance on a Launch
Campaign and sends the person there (`online_payments`, one open page per invoice or campaign,
valid for an hour). The amount always comes from us. Whether it was paid only ever comes from
Razorpay's API: the person coming back, the signed webhook and the hourly job each just make us ask.
The campaign or invoice and then the payment are locked while booking, so money is booked once.
Campaign money goes on `launch_ledger`, which settles that campaign's invoices. Money that no longer
fits (the invoice was paid another way) isn't booked; admins are asked to refund it. Test keys move
no real money, so only admins can use them and nothing is booked.

## Instagram

A creator logs in on instagram.com and comes back to `/app/instagram` with a code; `state` is a
signed token for that user, so nobody can slip their own login into someone else's session.
`services/instagram_accounts.py` accepts it only when the username is the profile's handle: that
proves ownership without a bio code. One Instagram account can stand behind one page.

- **What we keep** (`instagram_accounts`): the account's ids and username, and an access token that
  only allows reading, encrypted with a key derived from `SECRET_KEY` (`security.seal`). After
  changing `SECRET_KEY`, people simply connect again.
- **Once a day** the hourly job reads each account: the follower count, and the numbers of the page's
  Launch Campaign posts for two weeks after posting. Those count as confirmed; numbers the NextBanyan
  team confirmed by hand are never replaced. Tokens last 60 days and are renewed after 30. When access
  has ended, the page is told once to connect again.
- **While connected** a page can't type its follower count, and a jump in it needs no new check.
  Following a rename on Instagram is fine; any other handle disconnects and starts the checks over.
- **Leaving:** Disconnect in the profile, or remove the app at Instagram, which calls a signed
  webhook. The token goes at once; the ids stay, because people usually ask Meta to have their data
  deleted after removing the app, and Meta only sends an id. That request also erases the post
  numbers we read. `/data-deletion` explains it to them.

## Auth and sessions

- Passwords: argon2id (m=19 MiB, t=2, p=1 — OWASP baseline, sized for a 1 GB server). Unknown
  emails still run a dummy verification so response timing doesn't reveal accounts. Three checks run
  at a time; the rest queue, so a flood of logins can't use up the memory. `core/passwords.py`
  refuses the obvious ones ("Welcome@123", the person's own name).
- Guessing: after 10 wrong passwords in a row an account's logins pause for 1 to 15 minutes. Devices
  that logged in before carry a signed cookie (`double_device`) and skip the pause, so nobody can
  lock an owner out on purpose.
- **Access token:** HS256 JWT (15 min) in the httpOnly cookie `double_access` (`Path=/api`,
  `SameSite=Lax`, `Secure` once HTTPS is on). Expiry is checked against `app.core.clock`.
- **Refresh token:** opaque random string in `double_refresh` (`Path=/api/v1/auth`, 30 days);
  only its SHA-256 is stored. Every refresh rotates it. Presenting a rotated token again revokes the
  whole token family (theft detection), except within a 20-second grace window that covers two
  tabs refreshing at once.
- Every password change goes through `set_password`: it revokes all refresh tokens and reset links,
  and `sessions_valid_from` ends access tokens at once. Logging in, refreshing and changing a
  password lock the user's row, so no session slips through in between. Reset links are emailed
  (three an hour at most); until email is set up, admins create them on the person's account page.
  Links carry their token after a `#`, so it never reaches a server log.
- Rate limits (slowapi, per process): signup, login, refresh, forgot/reset password; code issuing
  and redeeming get DB-backed limits too.

## What "verified" promises

Brands choose and pay by a creator's handle and numbers, so the badge covers exactly what the team
saw. A new handle, platform or profile link needs a new check (ownership too). So do audience
changes, and follower, reach or share numbers more than 25% above the last approved ones
(`approved_numbers`), however small the steps. An approval carries a fingerprint of what was on the
admin's screen (`review_key`) and is refused if the page changed since, so nobody can swap in a
famous handle just before the button is pressed.

## Authorisation

Two layers, both required on every endpoint:
1. **Role** — dependencies in `app/api/deps.py` (`AdminUser`, `OwnerOrAdmin`, `Redeemer`, …).
2. **Ownership** — `app/services/access.py` (`business_for`, `campaign_for`, `deal_for`,
   `assert_can_redeem_at`, …): 404 if it doesn't exist, 403 if it isn't yours. Admins pass.

## What admins can do

Admins pass every ownership check, so they use the same endpoints and screens as everyone else. On
top of that:

- **Opening an account** (`core/acting.py`, `services/accounts.py::open_account`): the admin gets an
  access token for that person with their own id in the `act` claim, valid for an hour. The request
  then runs as that person, with exactly their rights. `services/audit.py` records the admin as the
  one who did it and the person under `on_behalf_of`, the app shows a bar on every screen, and the
  person gets a notice (once a day at most). The admin's own login stays underneath in the refresh
  cookie: "Back to admin", or the hour ending, brings it back. What belongs to the person alone
  (password, email and WhatsApp updates, connecting Instagram) is refused through `AccountHolder`.
  Admin accounts can't be opened, and nobody can disable or delete themselves, so one always stays.
- **Their own password again** (`your_password`) is needed for what can't be taken back or gives
  someone access: password links, a new login email, new admins, deleting, messages to many people.
- **Activity** (`services/activity.py`): one sentence for each kind of audit row; a test fails when an
  action has none. Rows are found by person, business or creator, or by any name, code or number.
- **Corrections:** a bill can be corrected or cancelled until it's on an invoice; commission and fees
  are worked out again. A payment can be undone (`services/money.py`) unless it was really paid
  online; what it paid for is due again. Both need a reason, which both sides see.
- **Insights** (`services/insights.py`) counts from the same tables and the audit log; nothing extra is
  collected about anyone.
- **System** (`services/system.py`): each hourly run is kept in `job_runs` for a month. The job tells
  admins, once a day, when backups or the disk need attention. The API only reads the time and size
  of the backup files.

## Testing

`pytest` runs against the real `double_test` Postgres database: the schema is rebuilt with the
Alembic migrations at session start (so migrations are tested too), and every table except
cities/localities is truncated after each test. `app.core.clock.advance()` moves time forward.

_This document grows with each phase._
