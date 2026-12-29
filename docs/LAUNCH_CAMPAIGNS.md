# Launch Campaigns

Source: the LocalPulse project document ("introduce this in NextBanyan as a feature called Launch
Campaigns"). This file records what was built from it, the decisions taken where the document left
room, and what is deliberately left for later. Progress lives in `PLAN.md` (Phase 10).

## The idea

NextBanyan grows from local influencer promotions into one platform with three ways to promote:

| Product | For | How |
|---|---|---|
| Local Promotions | Cafés, restaurants, gyms, salons | Existing: one-time codes, commission on verified bills |
| Creator Promotions | Brands booking specific creators | A Launch Campaign with hand-picked pages ("Find pages") |
| Launch Campaigns | Movies, car launches, cosmetics, apps, events, PR agencies | One brief, dozens of pages, fixed offers |

All three share the creator database, audience data, payments and reporting.

## What was built

**Creator ecosystem (brief §1).** Creators register as an influencer or a page: meme, movie and fan,
city, automobile, college, fashion and beauty, news and entertainment. Each has languages, a content
rating (family, general, mature), self-reported median reach and shares, a rate card (post, story,
reel) and a UPI ID for payouts. Brands and agencies sign up as business categories (film, agency,
automobile, beauty, fashion, events, app) and skip the branch step.

**Ownership check (§9).** Every profile gets a `BANYAN-XXXXXX` code. The creator puts it in their
bio; an admin confirms it. Only confirmed pages receive Launch offers. Changing the handle clears
the check; changing the account type sends a verified page back for review.

**Planning (§2, §3, §5, §7②).** A brand picks an industry playbook (creative idea, what earns the
bonus, a suggested page mix), a schedule (one drop, the five-wave movie release, or a three-wave
product launch), targeting (states, cities, ages, languages, edgiest tone), and lines of pages per
wave (type × number × base fee × bonus). "Recommend a mix" splits the budget across waves and page
types at the median rate matching pages actually charge (NextBanyan's starting prices fill in until at
least three pages list a rate) and says where supply is short. The money box shows base fees,
bonuses, NextBanyan's fee and the cap, exactly as in the brief's mock-up, plus a preview of the offer a
page owner will see.

**Smart matching (§7①).** Pages are ranked 0–100: geography share 30, age share 20, reach 20 (log
scale, so relevance beats size), engagement (shares per 1,000 reached) 10, delivery record 10, price
fit 10. Reach and shares switch from self-reported to confirmed numbers once a page has two
confirmed posts. Every score comes with a reason ("80% of followers in Telangana · 75% aged 18–34 ·
Telugu · median reach 40K (self-reported) · …"). Weights live in
`backend/app/core/launch_matching_config.py`.

**One-click mass promotion (§6).** Launching (after three declarations: rights to the material, no
fake reviews or misleading claims, ads labelled) sends fixed offers to the best pages per line.
Pages have 24 hours (a setting) to accept; a decline or an expired offer goes to the next best page
automatically. Brands can also hand-pick pages or invite a saved group.

**Content and publishing (§6, §9).** Pages upload drafts (up to 4 images, or a link). The caption
must carry an ad label (#ad, Sponsored, Paid partnership…) in its first 125 characters, the part
Instagram shows before "more". The brand approves or asks for changes. Approved pages get a tracking
link, a reminder when their window opens, and post inside the wave's window (early posts are
refused, late ones flagged). They then paste the post link and the NextBanyan team verifies it.

**Results and money (§4, §7④, §8).** Fixed fee plus performance bonus, as the brief recommends.
- Link-click bonuses use NextBanyan's tracking links (`/r/<code>`, UTM-tagged redirect). A click counts
  once per visitor per 24 hours (first-party cookie, falling back to IP + browser), never from bots
  or link previews, and not before the post is live. One IP sending most clicks, bot-heavy traffic
  or a burst in one minute holds the bonus for a human decision.
- Conversion bonuses (test drives, purchases, installs) are confirmed by the brand.
- Pages send insights (views, reach, shares, likes) with a screenshot; outliers are flagged.
- Base fees are due 48 hours after verification; bonuses 48 hours after they're earned. The NextBanyan
  team records each payout; the page confirms it arrived.
- The brand dashboard shows posts live and pending, views and shares (with the note that summed
  reach isn't unique reach), results, cost per result, cost per 1,000 views, best pages, daily
  clicks, budget left and money in and out. Best pages can be saved as a group and rebooked (§7⑤).
- **Invoices** (`services/launch_invoices.py`). The NextBanyan team creates an invoice from the campaign
  page or the invoice list: verified posts and earned bonuses that aren't on an invoice yet, grouped
  by kind of page and price, plus the fee. A campaign can have several; the fee on each is the fee
  on everything invoiced so far minus the fee already charged, so together they always equal what the
  campaign owes. Tax uses the `invoice_tax_bps` setting and is set aside before any refund. Invoices
  are marked paid by themselves once the payments recorded on the campaign cover them, oldest first.
  Voiding one gives its work back; payments stay on the campaign.
- Disputes can be raised by either side and resolved by the NextBanyan team (optionally cancelling the
  booking, which frees the slot for another page).

**Operations.** Admins get a Launch queue: payouts due (with the page's UPI ID), posts to verify,
insights to confirm, held bonuses, disputes, drafts waiting, invoices to create and campaign money
to collect or refund. The hourly verification job also expires offers, decides bonuses and sends reminders.

**Public site.** `/launch` explains the product with the brief's calculator (Movie / Car launch /
Cosmetics), the page owner's offer, the flow, the earning model for meme pages, the industry table,
safeguards and pricing. The home page introduces the three products.

## Decisions where the brief left room

1. **Fee on delivered work, not on the cap.** The brand is quoted the cap (creators + 20%), but is
   charged only for verified posts and earned bonuses plus 20% of those. Unfilled slots and unearned
   bonuses cost nothing and unused money is refunded. Same revenue at full delivery, more trust.
2. **Fixed offers, no counter-offers.** The point of the brief's flow is not negotiating with 80
   admins. Pages accept or decline; prices come from real rates so most accept.
3. **Creator Promotions = a Launch Campaign with hand-picked pages**, instead of a third flow.
4. **Manual where the brief says manual.** Ownership, delivery and insights are checked by the
   NextBanyan team ("initially, handle approvals and verification manually"). No Instagram API calls.
5. **Money flows through NextBanyan.** The brand pays NextBanyan (recorded in the campaign ledger), NextBanyan
   pays the pages (recorded per booking) and refunds what is unused. No payment gateway yet.
6. **Clicks are treated as weak evidence.** UTM tags let brands check bookings in their own
   analytics; conversions are preferred where the brand can confirm them.
7. **Fee and offer expiry are settings** (`launch_fee_bps` 20%, `launch_offer_expiry_hours` 24),
   copied onto each campaign when it is created.

## Not built yet (and why)

- **Meme designer marketplace (§7③).** Separate earnings for designers and pages. Wait until
  agencies have paid and come back; the money maths already supports it (₹500 + ₹2,500 → ₹750 fee →
  ₹3,750, see `tests/test_launch_fees.py`).
- **Instagram Graph API** for publishing and insights: needs a Meta app and review.
- **Payment gateway and automated payouts** (e.g. RazorpayX): talk to a CA first about GST on the
  full invoice and TDS on page payouts; collect PAN when payouts cross the TDS threshold.
- **Email/WhatsApp notifications.** In-app only, like the rest of NextBanyan.

## Running it locally

```bash
cd backend
uv run python -m app.cli demo --with-activity --launch   # Sunrise Pictures + 8 Telugu pages
```

Logins for the Launch demo are saved next to the main demo logins file, with `-launch` in the name.
