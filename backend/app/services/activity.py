"""What everyone did, in plain sentences, for the NextBanyan team.

Everything that happens is recorded by `services/audit.py`. `TEXT` has a line for every action:

- `{it}` is what it was done to, and `{its}` the same with 's ("their" for your own account).
- `{page}`, `{campaign}`, `{business}`… come from what it was done to; other names from the row's
  `data`, already formatted: `{amount}` is `amount_paise` in rupees.
- A part in [brackets] is left out when something in it is missing.
- "action=value" is used when the row's new status is that value.

The tests refuse to record an action that has no line here.
"""

import re
import uuid
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import ColumnElement, Select, String, and_, cast, func, or_, select
from sqlalchemy.orm import Session

from app.core import clock
from app.models import (
    AuditLog,
    Branch,
    Business,
    Campaign,
    Deal,
    InfluencerPayout,
    InfluencerProfile,
    Invoice,
    LaunchBooking,
    LaunchCampaign,
    Lead,
    OfferCode,
    OnlinePayment,
    PageGroup,
    Redemption,
    User,
)
from app.models.enums import Role
from app.schemas.activity import ActivityDetail, ActivityEntry, Area
from app.schemas.common import PageParams
from app.services.audit import ON_BEHALF_OF
from app.services.launch_fees import rupees
from app.services.matching import pct
from app.services.platform_settings import SPECS

AREAS: dict[Area, tuple[str, ...]] = {
    "accounts": ("user.", "staff.", "updates.", "message."),
    "businesses": ("business.", "branch."),
    "creators": ("influencer.", "instagram."),
    "local": ("campaign.", "deal."),
    "bills": ("code.", "redemption."),
    "launch": ("launch.", "launch_booking.", "page_group."),
    "money": ("payout.", "invoice.", "payment."),
    "enquiries": ("lead.",),
    "platform": ("settings.", "place.", "verification_job.", "demo."),
}

TEXT = {
    "user.signed_up": "signed up[ as a {role}]",
    "user.created": "created an account for {it}[ ({role})]",
    "user.updated": "changed {its} name or phone",
    "user.email_changed": "changed {its} login email",
    "user.logged_in": "logged in[ ({device})]",
    "user.logged_out": "logged out",
    "user.logins_paused": "paused {its} login[ after {wrong_passwords} wrong passwords]",
    "user.password_changed": "changed {its} password",
    "user.password_reset_requested": "asked for a new password for {it}",
    "user.password_reset": "chose a new password with a password link",
    "user.reset_link_created": "created a password link for {it}",
    "user.signed_out": "signed {it} out on all devices",
    "user.enabled": "enabled {its} account again",
    "user.disabled": "disabled {its} account[: {reason}]",
    "user.message_sent": "sent {it} a message[: {title}]",
    "user.account_opened": "opened {its} account",
    "user.deleted": "deleted {its} account",
    "message.sent": "sent a message to {to}[: {title}]",
    "staff.added": "added {it} to the staff[ of {business}]",
    "staff.updated": "changed {its} staff account[ at {business}]",
    "staff.removed": "removed {it} from the staff[ of {business}]",
    "updates.email_confirmed": "confirmed their email address",
    "updates.email_on": "turned on updates by email",
    "updates.email_off": "turned off updates by email",
    "updates.whatsapp_connected": "connected WhatsApp",
    "updates.whatsapp_disconnected": "disconnected WhatsApp",
    "updates.whatsapp_on": "turned on updates on WhatsApp",
    "updates.whatsapp_off": "turned off updates on WhatsApp",
    #
    "business.created": "set up the business {it}",
    "business.created_by_admin": "set up the business {it}",
    "business.updated": "changed the details of {it}",
    "business.status_changed=active": "made {it} active again",
    "business.status_changed=suspended": "suspended {it}",
    "branch.created": "added the branch {it}",
    "branch.updated": "changed the branch {it}",
    "branch.pricing_plan_changed": "changed how {it} pays us",
    #
    "influencer.created": "created the page {it}",
    "influencer.updated": "changed the page {it}",
    "influencer.audience_updated": "changed the audience of {it}",
    "influencer.insights_uploaded": "uploaded an audience screenshot for {it}",
    "influencer.portfolio_added": "added pictures to {its} portfolio",
    "influencer.portfolio_removed": "removed a picture from {its} portfolio",
    "influencer.verified": "approved {it}",
    "influencer.rejected": "turned down {it}[: {note}]",
    "influencer.pending": "put {it} back in the queue",
    "influencer.reverification_required": "sent {it} back to be checked[: {reason}]",
    "influencer.ownership_reset": "renamed a page[ from {old_handle} to {new_handle}], so we have "
    "to check again who owns it",
    "influencer.ownership_verified": "confirmed who owns {it}",
    "influencer.ownership_cleared": "took back the confirmation of who owns {it}",
    "instagram.connected": "connected {it} to Instagram",
    "instagram.disconnected": "disconnected {it} from Instagram",
    "instagram.erased": "deleted what we read from Instagram about {it}, as they asked",
    #
    "campaign.created": "created the campaign {it}",
    "campaign.updated": "changed the campaign {it}",
    "campaign.status_changed=active": "started the campaign {it}",
    "campaign.status_changed=paused": "paused the campaign {it}",
    "campaign.status_changed=completed": "finished the campaign {it}",
    "campaign.status_changed=cancelled": "cancelled the campaign {it}",
    "deal.proposed": "invited {page} to {campaign}[ at {commission} commission]",
    "deal.countered": "asked for other terms for {page} in {campaign}[: {commission} commission]",
    "deal.accepted": "accepted the deal of {page} in {campaign}[ at {commission} commission]",
    "deal.declined": "declined the invitation of {page} to {campaign}",
    "deal.withdrawn": "withdrew the invitation of {page} to {campaign}",
    "deal.ended": "ended the deal of {page} in {campaign}",
    "deal.closed_with_campaign": "closed the deal of {page}, because {campaign} is over",
    #
    "redemption.created": "entered {it}[ with the code {code}]",
    "redemption.created=flagged": "entered {it}[ with the code {code}], and it needs a check",
    "redemption.refunded": "refunded {it}[: {note}]",
    "redemption.approved": "approved {it}[: {note}]",
    "redemption.rejected": "rejected {it}[: {note}]",
    "redemption.verified": "counted {it}: the time for a refund is over",
    "redemption.corrected": "corrected {it}[: {reason}]",
    "redemption.cancelled": "cancelled {it}[: {reason}]",
    "code.cancelled": "cancelled the code {it}[: {reason}]",
    #
    "launch.created": "created the Launch Campaign {it}",
    "launch.updated": "changed the Launch Campaign {it}",
    "launch.launched": "started the Launch Campaign {it}[ and sent {offers_sent} offers]",
    "launch.completed": "finished the Launch Campaign {it}",
    "launch.cancelled": "cancelled the Launch Campaign {it}",
    "launch.line_added": "asked for more pages in {it}",
    "launch.line_updated": "changed the number of pages in {it}",
    "launch.funding_recorded": "recorded money received for {it}[: {amount}]",
    "launch.refund_recorded": "recorded money paid back for {it}[: {amount}]",
    "launch.funding_removed": "removed {amount} received for {it}: a mistake",
    "launch.refund_removed": "removed {amount} paid back for {it}: a mistake",
    "page_group.created": "saved the page group {it}",
    "page_group.deleted": "deleted the page group {it}",
    "launch_booking.offered": "offered {page} a place in {campaign}[ for {base}]",
    "launch_booking.accepted": "accepted the offer to {page} in {campaign}",
    "launch_booking.declined": "declined the offer to {page} in {campaign}[: {reason}]",
    "launch_booking.withdrawn": "withdrew the offer to {page} in {campaign}",
    "launch_booking.withdrawn_with_campaign": "withdrew the offer to {page}, because {campaign} "
    "was cancelled",
    "launch_booking.expired": "closed the offer to {page} in {campaign}: no answer in time",
    "launch_booking.draft_submitted": "sent {page}'s draft for {campaign}",
    "launch_booking.draft_approved": "approved {page}'s draft for {campaign}",
    "launch_booking.draft_changes_requested": "asked for changes to {page}'s draft for {campaign}",
    "launch_booking.published": "posted for {campaign} on {page}",
    "launch_booking.delivery_verified": "checked {page}'s post for {campaign}",
    "launch_booking.metrics_submitted": "sent the numbers of {page}'s post for {campaign}",
    "launch_booking.metrics_confirmed": "confirmed the numbers of {page}'s post for {campaign}",
    "launch_booking.metrics_from_instagram": "read the numbers of {page}'s post for {campaign} "
    "from Instagram",
    "launch_booking.conversions_recorded": "recorded the results of {page}'s post for {campaign}",
    "launch_booking.bonus_earned": "worked out that {page} earned the bonus in {campaign}",
    "launch_booking.bonus_missed": "worked out that {page} missed the bonus in {campaign}",
    "launch_booking.bonus_held": "held {page}'s bonus in {campaign} until someone checks it",
    "launch_booking.bonus_decided": "decided about {page}'s bonus in {campaign}",
    "launch_booking.base_paid": "paid {page} for the work in {campaign}[: {amount}]",
    "launch_booking.bonus_paid": "paid {page} the bonus in {campaign}[: {amount}]",
    "launch_booking.payment_confirmed": "confirmed that {page} got the money for {campaign}",
    "launch_booking.payment_removed": "removed the payment of {amount} to {page} for {campaign}: "
    "a mistake",
    "launch_booking.cancelled": "cancelled {page}'s booking in {campaign}[: {reason}]",
    "launch_booking.cancelled_with_campaign": "cancelled {page}'s booking, because {campaign} was "
    "cancelled",
    "launch_booking.dispute_raised": "reported a problem with {page} in {campaign}[: {reason}]",
    "launch_booking.dispute_resolved": "settled the problem with {page} in {campaign}"
    "[: {resolution}]",
    #
    "payout.recorded": "recorded what {business} paid {page}[: {amount}]",
    "payout.confirmed": "confirmed that {page} got the money from {business}[: {amount}]",
    "payout.removed": "removed the payment of {amount} from {business} to {page}: a mistake",
    "invoice.created": "made an invoice for {business}[: {total}]",
    "invoice.issued": "sent out {it} to {business}[: {total}]",
    "invoice.paid": "marked {it} of {business} as paid",
    "invoice.unpaid": "marked {it} of {business} as not paid after all",
    "invoice.void": "cancelled {it} of {business}",
    "payment.started": "started an online payment[ of {amount}][ for {for}]",
    "payment.received": "received an online payment[ of {amount}][ for {it}]",
    "payment.refunded": "sent back an online payment[ of {amount}][ for {it}]",
    #
    "lead.received": "sent an enquiry[ for {business}]",
    "lead.updated": "updated the enquiry from {it}",
    #
    "settings.updated": "changed the setting “{it}”",
    "place.added": "added {name} to the places people can choose",
    "place.renamed": "renamed {old_name} to {name}",
    "place.removed": "removed {name} from the places people can choose",
    "verification_job.run": "ran the hourly check by hand",
    "demo.seeded": "added demo data",
    "demo.launch_seeded": "added demo data for Launch Campaigns",
}

# Done by someone who isn't logged in, so all we know is that somebody did.
BY_A_VISITOR = {"user.password_reset_requested", "lead.received"}

LABELS = {
    "budget": "Budget",
    "email_on": "Email updates",
    "follower_count": "Followers",
    "full_name": "Name",
    "gstin": "GSTIN",
    "insights_url": "Audience link",
    "is_active": "Active",
    "logo_url": "Logo",
    "payout_upi": "UPI ID for payments",
    "platform_url": "Page link",
    "post_url": "Post",
    "slug": "Offer link",
    "until": "Open until",
}
ROLES = {
    Role.admin: "admin",
    Role.business_owner: "business owner",
    Role.business_staff: "staff member",
    Role.influencer: "creator",
}
# Values written as our own code words, so "per_bill" reads as "per bill". Never what people typed.
CODE_WORDS = {
    "account_type", "business_type", "category", "content_rating", "fields", "flags", "kind",
    "languages", "new", "niches", "old", "pricing_plan", "side", "source", "status", "was",
}  # fmt: skip
# Said elsewhere, or no use to anyone.
HIDDEN = {ON_BEHALF_OF, "managed", "draft", "by", "business", "page"}


def knows(action: str) -> bool:
    return action in TEXT or any(key.startswith(f"{action}=") for key in TEXT)


# ---- what it was done to ---------------------------------------------------------------------


@dataclass(frozen=True)
class Subject:
    words: dict[str, str]  # "it", and what else the sentence can name
    link: str | None = None


Key = tuple[str, str]  # entity type and id


def _subjects(db: Session, rows: Iterable[AuditLog]) -> dict[Key, Subject]:
    """Names and links of everything the rows are about, with one query for each kind of thing."""
    ids: dict[str, set[uuid.UUID]] = defaultdict(set)
    found: dict[Key, Subject] = {}
    for row in rows:
        if row.entity_type == "platform_setting" and row.entity_id in SPECS:
            words = {"it": SPECS[row.entity_id].label}
            found[row.entity_type, row.entity_id] = Subject(words, "/admin/settings")
            continue
        try:
            ids[row.entity_type].add(uuid.UUID(row.entity_id or ""))
        except ValueError:
            continue

    def add(kind: str, id_: uuid.UUID, link: str | None, it: str, **more: str) -> None:
        found[kind, str(id_)] = Subject({"it": it, **more}, link)

    def load(kind: str, stmt: Select[Any], model: Any) -> Sequence[Any]:
        return db.execute(stmt.where(model.id.in_(ids[kind]))).all() if ids[kind] else ()

    handle = InfluencerProfile.handle
    for user_id, name in load("user", select(User.id, User.full_name), User):
        add("user", user_id, f"/admin/users/{user_id}", name)
    for id_, name in load("business", select(Business.id, Business.name), Business):
        add("business", id_, f"/admin/businesses/{id_}", name)
    stmt = select(Branch.id, Branch.name, Business.id, Business.name).join(Branch.business)
    for id_, name, business_id, business in load("branch", stmt, Branch):
        full = name if business.lower() in name.lower() else f"{name} ({business})"
        add("branch", id_, f"/admin/businesses/{business_id}", full)
    stmt = select(InfluencerProfile.id, handle)
    for id_, page in load("influencer_profile", stmt, InfluencerProfile):
        add("influencer_profile", id_, f"/admin/verification/{id_}", f"@{page}")
    for id_, title in load("campaign", select(Campaign.id, Campaign.title), Campaign):
        add("campaign", id_, f"/admin/campaigns/{id_}", title)
    stmt = select(Deal.id, handle, Campaign.title).join(Deal.influencer).join(Deal.campaign)
    for id_, page, title in load("deal", stmt, Deal):
        words = {"page": f"@{page}", "campaign": title}
        add("deal", id_, f"/app/deals/{id_}", f"@{page} in {title}", **words)
    stmt = (
        select(Redemption.id, Redemption.bill_amount_paise, Branch.name, OfferCode.code)
        .join(Redemption.branch)
        .join(Redemption.code)
    )
    for id_, amount, branch, code in load("redemption", stmt, Redemption):
        it = f"a {rupees(amount)} bill at {branch}"
        add("redemption", id_, f"/admin/bills?q={code}", it, code=code)
    for id_, code in load("code", select(OfferCode.id, OfferCode.code), OfferCode):
        add("code", id_, f"/admin/codes?q={code}", code)
    stmt = (
        select(InfluencerPayout.id, Business.id, Business.name, handle)
        .join(Business, Business.id == InfluencerPayout.business_id)
        .join(InfluencerProfile, InfluencerProfile.id == InfluencerPayout.influencer_id)
    )
    for id_, business_id, business, page in load("payout", stmt, InfluencerPayout):
        words = {"business": business, "page": f"@{page}"}
        add("payout", id_, f"/admin/businesses/{business_id}", f"@{page}", **words)
    stmt = select(Invoice.id, Invoice.number, Business.name).join(
        Business, Business.id == Invoice.business_id
    )
    for id_, number, business in load("invoice", stmt, Invoice):
        it = f"invoice {number}" if number else "a draft invoice"
        add("invoice", id_, f"/admin/invoices/{id_}", it, business=business)
    stmt = select(LaunchCampaign.id, LaunchCampaign.title)
    for id_, title in load("launch_campaign", stmt, LaunchCampaign):
        add("launch_campaign", id_, f"/admin/launch/{id_}", title)
    stmt = (
        select(LaunchBooking.id, handle, LaunchCampaign.title)
        .join(LaunchBooking.influencer)
        .join(LaunchBooking.campaign)
    )
    for id_, page, title in load("launch_booking", stmt, LaunchBooking):
        words = {"page": f"@{page}", "campaign": title}
        add("launch_booking", id_, f"/admin/launch/bookings/{id_}", f"@{page} in {title}", **words)
    stmt = (
        select(
            OnlinePayment.id, Invoice.id, Invoice.number, LaunchCampaign.id, LaunchCampaign.title
        )
        .outerjoin(Invoice, Invoice.id == OnlinePayment.invoice_id)
        .outerjoin(LaunchCampaign, LaunchCampaign.id == OnlinePayment.launch_campaign_id)
    )
    for id_, invoice_id, number, launch_id, title in load("online_payment", stmt, OnlinePayment):
        if invoice_id:
            add("online_payment", id_, f"/admin/invoices/{invoice_id}", f"invoice {number}")
        elif launch_id:
            add("online_payment", id_, f"/admin/launch/{launch_id}", title)
        else:
            add("online_payment", id_, "/admin/settings", "a test")
    for id_, name in load("lead", select(Lead.id, Lead.name), Lead):
        add("lead", id_, "/admin/leads", name)
    for id_, name in load("page_group", select(PageGroup.id, PageGroup.name), PageGroup):
        add("page_group", id_, None, name)
    return found


# ---- words -----------------------------------------------------------------------------------


def _plain_key(key: str) -> str:
    return key.removesuffix("_paise").removesuffix("_bps")


def _show(key: str, value: Any) -> str:
    """A value from a row's `data`, for people."""
    if value is None or value == "" or value == [] or value == {}:
        return "—"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, dict):
        return ", ".join(f"{_label(k)} {_show(k, v)}" for k, v in value.items())
    if isinstance(value, list):
        return ", ".join(_show(key, v) for v in value)
    if isinstance(value, int) and key.endswith("_paise"):
        return rupees(value)
    if isinstance(value, int) and key.endswith("_bps"):
        return pct(value)
    if key == "role" and value in ROLES:
        return ROLES[Role(value)]
    if key == "until":
        return f"{clock.to_ist(datetime.fromisoformat(value)):%-d %b %Y, %H:%M}"
    if key in CODE_WORDS and isinstance(value, str):
        return _plain_key(value).replace("_", " ")
    return str(value)


def _label(key: str) -> str:
    return LABELS.get(key) or _plain_key(key).replace("_", " ").capitalize()


def _details(row: AuditLog) -> list[ActivityDetail]:
    data = {k: v for k, v in (row.data or {}).items() if k not in HIDDEN and k != "status"}
    data = {k: v for k, v in data.items() if not k.endswith("_id") and k != "line"}
    details = []
    if "old" in data and "new" in data:  # one thing changed; the sentence says which
        key = row.entity_id or "" if row.entity_type == "platform_setting" else "new"
        old, new = data.pop("old"), data.pop("new")
        details.append(ActivityDetail(label="Change", old=_show(key, old), value=_show(key, new)))
    for key, value in data.items():
        if isinstance(value, dict) and value.keys() == {"old", "new"}:
            old, new = _show(key, value["old"]), _show(key, value["new"])
            details.append(ActivityDetail(label=_label(key), old=old, value=new))
        elif value not in (None, "", [], {}):
            details.append(ActivityDetail(label=_label(key), value=_show(key, value)))
    return details


def _fill(template: str, words: dict[str, str]) -> str:
    def part(match: re.Match[str]) -> str:
        names = re.findall(r"{(\w+)}", match[1])
        return match[1] if all(words.get(name) for name in names) else ""

    text = re.sub(r"\[([^\]]*)\]", part, template)
    return re.sub(r"{(\w+)}", lambda m: words.get(m[1]) or "something", text)


def _sentence(row: AuditLog, subject: Subject | None) -> str:
    data = row.data or {}
    words = {_plain_key(k): _show(k, v) for k, v in data.items() if v not in (None, "", [], {})}
    words |= subject.words if subject else {}
    it = words.setdefault("it", data.get("name") or data.get("handle") or "a deleted item")
    own = row.entity_type == "user" and row.entity_id == str(row.actor_user_id)
    words["its"] = "their" if own else f"{it}'s"
    status = data.get("new") or data.get("status")
    template = TEXT.get(f"{row.action}={status}") or TEXT.get(row.action)
    return _fill(template, words) if template else row.action.replace("_", " ").replace(".", ": ")


def area_of(action: str) -> Area:
    for area, prefixes in AREAS.items():
        if action.startswith(prefixes):
            return area
    return "platform"


def entries(db: Session, rows: Sequence[AuditLog]) -> list[ActivityEntry]:
    people = {r.actor_user_id for r in rows if r.actor_user_id}
    people |= {uuid.UUID(r.data[ON_BEHALF_OF]) for r in rows if ON_BEHALF_OF in (r.data or {})}
    users = {str(u.id): u for u in db.scalars(select(User).where(User.id.in_(people))) if people}
    subjects = _subjects(db, rows)
    out = []
    for row in rows:
        data = row.data or {}
        actor = users.get(str(row.actor_user_id))
        helped = users.get(data.get(ON_BEHALF_OF, ""))
        if actor:
            who = actor.full_name
        elif row.action in BY_A_VISITOR:
            who = data.get("name") or "Someone"
        else:
            who = "NextBanyan"
        subject = subjects.get((row.entity_type, row.entity_id or ""))
        out.append(
            ActivityEntry(
                id=row.id,
                created_at=row.created_at,
                who=who,
                for_name=helped.full_name if helped else None,
                actor_id=actor.id if actor else None,
                by_team=actor is not None and actor.role == Role.admin,
                text=_sentence(row, subject),
                link=subject.link if subject else None,
                area=area_of(row.action),
                details=_details(row),
                ip=row.ip,
            )
        )
    return out


# ---- finding ---------------------------------------------------------------------------------

By = Literal["team", "people", "system"]


@dataclass(frozen=True)
class Filters:
    area: Area | None = None
    by: By | None = None
    user_id: uuid.UUID | None = None  # done by them, for them or to their account
    business_id: uuid.UUID | None = None  # about the business and everything it did with us
    creator_id: uuid.UUID | None = None
    q: str | None = None
    start: date | None = None  # days in India
    end: date | None = None


def _names(key: str, id_: uuid.UUID) -> ColumnElement[bool]:
    """Said in the row itself, so what was removed since is still found."""
    return AuditLog.data[key].astext == str(id_)


def _about(kind: str, model: Any, *where: ColumnElement[bool]) -> ColumnElement[bool]:
    ids = select(cast(model.id, String)).where(*where)
    return and_(AuditLog.entity_type == kind, AuditLog.entity_id.in_(ids))


def _about_user(user_id: uuid.UUID) -> ColumnElement[bool]:
    return or_(
        AuditLog.actor_user_id == user_id,
        _names(ON_BEHALF_OF, user_id),
        and_(AuditLog.entity_type == "user", AuditLog.entity_id == str(user_id)),
    )


def _about_business(business_id: uuid.UUID) -> ColumnElement[bool]:
    local = select(Campaign.id).where(Campaign.business_id == business_id)
    deals = select(Deal.id).where(Deal.campaign_id.in_(local))
    launch = select(LaunchCampaign.id).where(LaunchCampaign.business_id == business_id)
    invoices = select(Invoice.id).where(Invoice.business_id == business_id)
    return or_(
        and_(AuditLog.entity_type == "business", AuditLog.entity_id == str(business_id)),
        _about("branch", Branch, Branch.business_id == business_id),
        _about("campaign", Campaign, Campaign.business_id == business_id),
        _about("deal", Deal, Deal.campaign_id.in_(local)),
        _about("redemption", Redemption, Redemption.campaign_id.in_(local)),
        _about("code", OfferCode, OfferCode.deal_id.in_(deals)),
        and_(AuditLog.entity_type == "payout", _names("business_id", business_id)),
        _about("invoice", Invoice, Invoice.business_id == business_id),
        _about("launch_campaign", LaunchCampaign, LaunchCampaign.business_id == business_id),
        _about("launch_booking", LaunchBooking, LaunchBooking.campaign_id.in_(launch)),
        _about("page_group", PageGroup, PageGroup.business_id == business_id),
        _about(
            "online_payment",
            OnlinePayment,
            or_(
                OnlinePayment.invoice_id.in_(invoices),
                OnlinePayment.launch_campaign_id.in_(launch),
            ),
        ),
    )


def _about_creator(profile_id: uuid.UUID) -> ColumnElement[bool]:
    deals = select(Deal.id).where(Deal.influencer_id == profile_id)
    kind = AuditLog.entity_type == "influencer_profile"
    return or_(
        and_(kind, AuditLog.entity_id == str(profile_id)),
        _about("deal", Deal, Deal.influencer_id == profile_id),
        _about("redemption", Redemption, Redemption.deal_id.in_(deals)),
        _about("code", OfferCode, OfferCode.deal_id.in_(deals)),
        and_(AuditLog.entity_type == "payout", _names("influencer_id", profile_id)),
        _about("launch_booking", LaunchBooking, LaunchBooking.influencer_id == profile_id),
    )


def _mentions(q: str) -> ColumnElement[bool]:
    """Names, emails, handles, titles, codes and invoice numbers, or anything that was stored."""

    def has(*columns: Any) -> ColumnElement[bool]:
        return or_(*(c.icontains(q, autoescape=True) for c in columns))

    people = select(User.id).where(has(User.full_name, User.email, User.phone))
    pages = select(InfluencerProfile.id).where(has(InfluencerProfile.handle))
    local = select(Campaign.id).where(has(Campaign.title))
    launch = select(LaunchCampaign.id).where(has(LaunchCampaign.title))
    codes = select(OfferCode.id).where(has(OfferCode.code))
    deal = or_(Deal.influencer_id.in_(pages), Deal.campaign_id.in_(local))
    booking = or_(LaunchBooking.influencer_id.in_(pages), LaunchBooking.campaign_id.in_(launch))
    bill = or_(has(Redemption.bill_number), Redemption.code_id.in_(codes))
    return or_(
        AuditLog.actor_user_id.in_(people),
        cast(AuditLog.data, String).icontains(q, autoescape=True),
        _about("user", User, User.id.in_(people)),
        _about("business", Business, has(Business.name)),
        _about("branch", Branch, has(Branch.name)),
        _about("influencer_profile", InfluencerProfile, has(InfluencerProfile.handle)),
        _about("campaign", Campaign, has(Campaign.title)),
        _about("launch_campaign", LaunchCampaign, has(LaunchCampaign.title)),
        _about("deal", Deal, deal),
        _about("launch_booking", LaunchBooking, booking),
        _about("redemption", Redemption, bill),
        _about("code", OfferCode, has(OfferCode.code)),
        _about("invoice", Invoice, has(Invoice.number)),
        _about("lead", Lead, has(Lead.name, Lead.business_name)),
    )


def _where(f: Filters) -> list[ColumnElement[bool]]:
    where: list[ColumnElement[bool]] = []
    if f.area is not None:
        starts = (AuditLog.action.startswith(p, autoescape=True) for p in AREAS[f.area])
        where.append(or_(*starts))
    if f.by is not None:
        team = select(User.id).where(User.role == Role.admin)
        actor = AuditLog.actor_user_id
        where.append(
            {
                "team": actor.in_(team),
                "people": actor.not_in(team),
                "system": actor.is_(None),
            }[f.by]
        )
    if f.user_id is not None:
        where.append(_about_user(f.user_id))
    if f.business_id is not None:
        where.append(_about_business(f.business_id))
    if f.creator_id is not None:
        where.append(_about_creator(f.creator_id))
    if f.q and (q := f.q.strip().lstrip("@")):
        where.append(_mentions(q))
    if f.start is not None:
        where.append(AuditLog.created_at >= clock.ist_midnight(f.start))
    if f.end is not None:
        where.append(AuditLog.created_at < clock.ist_midnight(f.end + timedelta(days=1)))
    return where


def find(db: Session, filters: Filters, params: PageParams) -> tuple[list[ActivityEntry], int]:
    where = _where(filters)
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*where)) or 0
    stmt = (
        select(AuditLog)
        .where(*where)
        .order_by(AuditLog.created_at.desc(), AuditLog.id)
        .limit(params.page_size)
        .offset(params.offset)
    )
    return entries(db, db.scalars(stmt).all()), total
