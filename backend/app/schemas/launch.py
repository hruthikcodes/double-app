"""Request and response models for Launch Campaigns."""

import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator

from app.models.enums import (
    AccountType,
    AgeBracket,
    BonusMetric,
    BonusStatus,
    BookingStatus,
    ContentRating,
    Language,
    LaunchIndustry,
    LaunchObjective,
    LaunchStatus,
    LedgerKind,
    PayoutKind,
    SubmissionStatus,
)
from app.schemas.business import Url
from app.schemas.geo import CityOut

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=140)]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Brief = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
OptionalText = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=2000)]
Deliverables = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)
]
ResultLabel = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=60)]
State = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Note = Annotated[str | None, StringConstraints(strip_whitespace=True, max_length=1000)]
RequiredNote = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]
Reference = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
BasePaise = Annotated[int, Field(ge=10_000, le=100_000_000)]  # ₹100 – ₹10 lakh per page
BonusPaise = Annotated[int, Field(ge=0, le=100_000_000)]
Pages = Annotated[int, Field(ge=1, le=500)]
BudgetPaise = Annotated[int, Field(ge=100_000, le=10_000_000_000)]  # ₹1,000 – ₹100 crore
Count = Annotated[int, Field(ge=0, le=2_000_000_000)]


# ---- planning --------------------------------------------------------------------------------


class WaveIn(BaseModel):
    name: Name
    brief: OptionalText = None
    publish_from: AwareDatetime
    publish_until: AwareDatetime

    @model_validator(mode="after")
    def _window(self) -> "WaveIn":
        if self.publish_until <= self.publish_from:
            raise ValueError("A wave's posting window must end after it starts.")
        return self


class LineTerms(BaseModel):
    """`pages_needed` pages at a base fee plus bonus. For meme designers it's the number of designs
    and the fee for each; designs earn no bonus."""

    account_type: AccountType
    pages_needed: Pages
    base_paise: BasePaise
    bonus_paise: BonusPaise = 0

    @model_validator(mode="after")
    def _designs_have_no_bonus(self) -> Self:
        if self.account_type == AccountType.designer and self.bonus_paise:
            raise ValueError("Designers are paid per design: set their bonus to ₹0.")
        return self


class LineIn(LineTerms):
    wave: Annotated[int, Field(ge=0, le=9)] = 0  # index into `waves`


class LaunchCampaignIn(BaseModel):
    business_id: uuid.UUID | None = None  # admins: the brand this managed campaign is for
    title: Title
    industry: LaunchIndustry
    objective: LaunchObjective
    brief: Brief
    deliverables: Deliverables
    dos_and_donts: OptionalText = None
    destination_url: Url = None
    target_city_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)
    target_states: list[State] = Field(default_factory=list, max_length=10)
    target_age_brackets: list[AgeBracket] = Field(default_factory=list, max_length=5)
    languages: list[Language] = Field(default_factory=list, max_length=5)
    max_content_rating: ContentRating = ContentRating.general
    launch_date: AwareDatetime | None = None
    budget_paise: BudgetPaise
    bonus_metric: BonusMetric = BonusMetric.none
    bonus_threshold: Annotated[int, Field(ge=1, le=1_000_000)] | None = None
    bonus_window_hours: Annotated[int, Field(ge=1, le=720)] = 24
    result_label: ResultLabel = None
    waves: list[WaveIn] = Field(min_length=1, max_length=10)
    lines: list[LineIn] = Field(min_length=1, max_length=50)

    @model_validator(mode="after")
    def _consistent(self) -> "LaunchCampaignIn":
        if any(line.wave >= len(self.waves) for line in self.lines):
            raise ValueError("Each line of pages must belong to one of the campaign's waves.")
        if self.bonus_metric == BonusMetric.none:
            if any(line.bonus_paise for line in self.lines):
                raise ValueError("Choose what earns the bonus, or set every bonus to ₹0.")
        elif self.bonus_threshold is None:
            raise ValueError("Say how many results earn the bonus.")
        if self.bonus_metric == BonusMetric.link_clicks and not self.destination_url:
            raise ValueError("Add the link that tracking links open, such as the booking page.")
        return self


class LaunchCampaignUpdate(BaseModel):
    """Changes allowed after launch (a draft is replaced whole with PUT)."""

    title: Title | None = None
    brief: Brief | None = None
    deliverables: Deliverables | None = None
    dos_and_donts: OptionalText = None
    destination_url: Url = None
    budget_paise: BudgetPaise | None = None


class LaunchIn(BaseModel):
    accept_declarations: bool

    @model_validator(mode="after")
    def _accepted(self) -> "LaunchIn":
        if not self.accept_declarations:
            raise ValueError("Confirm the declarations to launch.")
        return self


class LineAdd(LineTerms):
    wave_id: uuid.UUID


class LineUpdate(BaseModel):
    pages_needed: Pages


class RecommendIn(BaseModel):
    budget_paise: BudgetPaise
    industry: LaunchIndustry
    wave_weights: list[Annotated[int, Field(ge=0, le=100)]] = Field(
        default_factory=lambda: [100], min_length=1, max_length=10
    )
    languages: list[Language] = Field(default_factory=list, max_length=5)
    max_content_rating: ContentRating = ContentRating.general
    include_bonus: bool = True
    include_designers: bool = False

    @model_validator(mode="after")
    def _weights(self) -> "RecommendIn":
        if sum(self.wave_weights) <= 0:
            raise ValueError("Give at least one wave a share of the budget.")
        return self


class PlanOut(BaseModel):
    pages: int
    designs: int
    design_paise: int
    base_paise: int
    bonus_paise: int
    creator_paise: int
    fee_paise: int
    total_paise: int


class RecommendedLine(BaseModel):
    wave: int
    account_type: AccountType
    label: str
    pages_needed: int
    base_paise: int
    bonus_paise: int
    available_pages: int
    price_source: Literal["rates", "default"]


class RecommendationOut(BaseModel):
    fee_bps: int
    lines: list[RecommendedLine]
    plan: PlanOut
    notes: list[str]


class TemplateLine(BaseModel):
    account_type: AccountType
    label: str
    share_bps: int
    base_paise: int
    bonus_paise: int


class IndustryTemplateOut(BaseModel):
    industry: LaunchIndustry
    label: str
    creative_idea: str
    measurement: str
    result_label: str
    objective: LaunchObjective
    bonus_metric: BonusMetric
    bonus_threshold: int
    bonus_window_hours: int
    example_title: str
    example_brief: str
    deliverables: str
    guidelines: list[str]
    note: str | None
    mix: list[TemplateLine]


class WaveStepOut(BaseModel):
    day_offset: int
    name: str
    brief: str
    weight: int


class WaveTemplateOut(BaseModel):
    key: str
    label: str
    steps: list[WaveStepOut]


class AccountTypeOut(BaseModel):
    value: AccountType
    label: str
    promotes: str
    default_base_paise: int
    is_design: bool


class LaunchTemplatesOut(BaseModel):
    fee_bps: int
    offer_expiry_hours: int
    disclosure_rule: str
    payment_terms: str
    industries: list[IndustryTemplateOut]
    wave_templates: list[WaveTemplateOut]
    account_types: list[AccountTypeOut]


# ---- campaign --------------------------------------------------------------------------------


class WaveOut(BaseModel):
    id: uuid.UUID
    position: int
    name: str
    brief: str | None
    publish_from: datetime
    publish_until: datetime


class LineOut(BaseModel):
    id: uuid.UUID
    wave_id: uuid.UUID
    account_type: AccountType
    label: str
    pages_needed: int
    base_paise: int
    bonus_paise: int
    offered: int  # offers waiting for an answer
    committed: int  # pages that said yes and haven't dropped out
    delivered: int
    open_slots: int


class SpendOut(BaseModel):
    committed_creator_paise: int  # the most still payable to pages that said yes
    earned_creator_paise: int  # verified base fees + earned bonuses
    earned_fee_paise: int
    earned_total_paise: int  # what the brand owes for work done so far
    paid_out_paise: int  # paid to pages
    funded_paise: int  # paid by the brand, minus refunds
    refunded_paise: int
    tax_paise: int  # on invoices, plus the tax still to come on finished work not invoiced yet
    invoiced_paise: int  # finished work already on an invoice, before tax (drafts included)
    uninvoiced_paise: int  # finished work not on any invoice yet, before tax
    balance_paise: int  # funded minus owed (tax included); positive = unspent


class BookingCounts(BaseModel):
    offered: int = 0
    in_progress: int = 0
    delivered: int = 0
    declined: int = 0
    expired: int = 0
    withdrawn: int = 0
    cancelled: int = 0


class LaunchCampaignOut(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID
    business_name: str
    is_managed: bool
    title: str
    industry: LaunchIndustry
    objective: LaunchObjective
    brief: str
    deliverables: str
    dos_and_donts: str | None
    destination_url: str | None
    target_cities: list[CityOut]
    target_states: list[str]
    target_age_brackets: list[str]
    languages: list[str]
    max_content_rating: ContentRating
    launch_date: datetime | None
    budget_paise: int
    fee_bps: int
    offer_expiry_hours: int
    bonus_metric: BonusMetric
    bonus_threshold: int | None
    bonus_window_hours: int
    result_label: str | None
    bonus_condition: str | None
    guidelines: list[str]
    status: LaunchStatus
    declarations_accepted_at: datetime | None
    launched_at: datetime | None
    completed_at: datetime | None
    cancelled_at: datetime | None
    starts_at: datetime
    ends_at: datetime
    created_at: datetime
    updated_at: datetime
    waves: list[WaveOut]
    lines: list[LineOut]
    plan: PlanOut
    tax_bps: int  # today's invoice tax rate; the cap is quoted before tax
    spend: SpendOut
    payable_online_paise: int  # the most that can be paid online now; 0 while that's off
    counts: BookingCounts


class LaunchCampaignListItem(BaseModel):
    id: uuid.UUID
    title: str
    business_id: uuid.UUID
    business_name: str
    industry: LaunchIndustry
    status: LaunchStatus
    is_managed: bool
    budget_paise: int
    plan_total_paise: int
    pages_needed: int
    pages_committed: int
    starts_at: datetime
    ends_at: datetime
    created_at: datetime


class LaunchMatchBreakdown(BaseModel):
    geo: float
    age: float
    reach: float
    engagement: float
    track_record: float
    price: float
    portfolio: float  # designers only


class LaunchMatchOut(BaseModel):
    influencer_id: uuid.UUID
    handle: str
    display_name: str
    account_type: AccountType
    follower_count: int
    avatar_url: str | None
    languages: list[str]
    content_rating: ContentRating
    median_reach: int | None
    reach_verified: bool
    rate_post_paise: int | None
    launches_delivered: int
    portfolio: list[uuid.UUID]  # designers: images to show
    score: float
    breakdown: LaunchMatchBreakdown
    reasons: list[str]
    explanation: str
    booking_id: uuid.UUID | None = None
    booking_status: BookingStatus | None = None


class InviteIn(BaseModel):
    influencer_ids: list[uuid.UUID] = Field(default_factory=list, max_length=200)
    group_id: uuid.UUID | None = None

    @model_validator(mode="after")
    def _something(self) -> "InviteIn":
        if not self.influencer_ids and self.group_id is None:
            raise ValueError("Pick pages to invite or a saved group.")
        return self


class SkippedPage(BaseModel):
    influencer_id: uuid.UUID
    handle: str | None
    reason: str


class InviteResult(BaseModel):
    invited: int
    skipped: list[SkippedPage]
    open_slots: int


# ---- bookings --------------------------------------------------------------------------------


class BookingCampaignBrief(BaseModel):
    id: uuid.UUID
    title: str
    business_name: str
    industry: LaunchIndustry
    brief: str
    deliverables: str
    dos_and_donts: str | None
    guidelines: list[str]
    bonus_metric: BonusMetric
    bonus_condition: str | None
    bonus_window_hours: int
    launch_date: datetime | None
    status: LaunchStatus
    is_managed: bool


class BookingWaveBrief(BaseModel):
    id: uuid.UUID
    name: str
    brief: str | None
    publish_from: datetime
    publish_until: datetime


class PageBrief(BaseModel):
    id: uuid.UUID
    handle: str
    display_name: str
    account_type: AccountType
    follower_count: int
    avatar_url: str | None
    profile_url: str | None


class MetricsOut(BaseModel):
    views: int | None
    reach: int | None
    shares: int | None
    likes: int | None
    submitted_at: datetime | None
    confirmed_at: datetime | None
    from_instagram: bool  # read from the page's Instagram account, not sent in
    has_screenshot: bool


class DisputeOut(BaseModel):
    raised_at: datetime
    reason: str
    raised_by: Literal["page", "brand", "double"]
    resolved_at: datetime | None
    resolution: str | None


class BookingOut(BaseModel):
    id: uuid.UUID
    is_design: bool  # a design by a meme designer, rather than a post by a page
    status: BookingStatus
    source: str
    match_score: float | None
    base_paise: int
    bonus_paise: int
    max_earnings_paise: int
    campaign: BookingCampaignBrief
    wave: BookingWaveBrief
    line_id: uuid.UUID
    account_type: AccountType
    page: PageBrief
    offered_at: datetime
    offer_expires_at: datetime
    design_due_at: datetime | None  # designs only: when posting starts
    responded_at: datetime | None
    decline_reason: str | None
    tracking_url: str | None
    post_url: str | None
    published_at: datetime | None
    delivery_verified_at: datetime | None
    payout_due_at: datetime | None
    bonus_due_at: datetime | None
    metrics: MetricsOut
    conversions: int | None
    valid_clicks: int
    bonus_status: BonusStatus | None
    bonus_decided_at: datetime | None
    flag_reasons: list[str]
    cancel_reason: str | None
    completed_at: datetime | None
    dispute: DisputeOut | None
    base_paid_paise: int
    bonus_paid_paise: int
    payment_terms: str
    awaiting: Literal["page", "brand", "double"] | None
    next_step: str | None
    updated_at: datetime


class SubmissionOut(BaseModel):
    id: uuid.UUID
    version: int
    caption: str
    media_count: int
    media_link: str | None
    designer_handle: str | None  # a page's draft that uses this designer's work
    status: SubmissionStatus
    feedback: str | None
    reviewed_at: datetime | None
    created_at: datetime


class DesignOut(BaseModel):
    """An approved design the campaign's pages may post."""

    submission_id: uuid.UUID
    designer_handle: str
    caption: str
    media_count: int


class LaunchPayoutOut(BaseModel):
    id: uuid.UUID
    booking_id: uuid.UUID
    kind: PayoutKind
    amount_paise: int
    reference: str
    paid_at: datetime
    confirmed_at: datetime | None
    note: str | None


class TimelineEntry(BaseModel):
    at: datetime
    action: str
    actor: str | None
    note: str | None


class BookingDetail(BookingOut):
    submissions: list[SubmissionOut]
    designs: list[DesignOut]  # for a page writing its draft
    payouts: list[LaunchPayoutOut]
    timeline: list[TimelineEntry]


class DeclineIn(BaseModel):
    reason: Note = None


class ReviewIn(BaseModel):
    decision: Literal["approve", "changes"]
    feedback: Note = None

    @model_validator(mode="after")
    def _feedback(self) -> "ReviewIn":
        if self.decision == "changes" and not self.feedback:
            raise ValueError("Say what should change.")
        return self


class PublishIn(BaseModel):
    post_url: Annotated[str, Field(max_length=500)]


class ConversionsIn(BaseModel):
    conversions: Count


class MetricsConfirmIn(BaseModel):
    views: Count | None = None
    reach: Count | None = None
    shares: Count | None = None
    likes: Count | None = None


class BonusDecisionIn(BaseModel):
    earned: bool
    note: Note = None


class CancelIn(BaseModel):
    reason: RequiredNote


class DisputeIn(BaseModel):
    reason: RequiredNote


class ResolveIn(BaseModel):
    resolution: RequiredNote
    cancel_booking: bool = False


class LaunchPayoutIn(BaseModel):
    kind: PayoutKind
    amount_paise: Annotated[int, Field(ge=1, le=10_000_000_000)]
    reference: Reference
    paid_at: AwareDatetime | None = None
    note: Note = None


class LedgerIn(BaseModel):
    kind: LedgerKind
    amount_paise: Annotated[int, Field(ge=1, le=10_000_000_000)]
    reference: Reference
    received_at: AwareDatetime | None = None
    note: Note = None


class PayAdvanceIn(BaseModel):
    amount_paise: Annotated[int, Field(ge=100, le=10_000_000_000)]


class LedgerOut(BaseModel):
    id: uuid.UUID
    kind: LedgerKind
    amount_paise: int
    reference: str
    received_at: datetime
    note: str | None
    created_at: datetime


class PageGroupIn(BaseModel):
    business_id: uuid.UUID | None = None  # admins
    name: Name
    influencer_ids: list[uuid.UUID] = Field(min_length=1, max_length=200)


class PageGroupOut(BaseModel):
    id: uuid.UUID
    business_id: uuid.UUID
    name: str
    pages: list[PageBrief]
    created_at: datetime


# ---- results ---------------------------------------------------------------------------------


class PageResult(BaseModel):
    booking_id: uuid.UUID
    page: PageBrief
    wave_name: str
    status: BookingStatus
    published_at: datetime | None
    post_url: str | None
    base_paise: int
    bonus_paise: int
    earned_paise: int  # base (if verified) + bonus (if earned)
    cost_paise: int  # earned + NextBanyan's fee on it
    views: int | None
    reach: int | None
    shares: int | None
    valid_clicks: int
    conversions: int | None
    results: int  # clicks or conversions, whichever the campaign measures
    cost_per_result_paise: int | None
    bonus_status: BonusStatus | None


class WaveResult(BaseModel):
    wave_id: uuid.UUID
    name: str
    publish_from: datetime
    publish_until: datetime
    pages_booked: int
    posts_published: int
    views: int
    valid_clicks: int
    conversions: int


class DailyClicks(BaseModel):
    date: str  # YYYY-MM-DD in India time
    valid_clicks: int


class DesignResult(BaseModel):
    booking_id: uuid.UUID
    page: PageBrief
    wave_name: str
    status: BookingStatus
    base_paise: int
    cost_paise: int  # fee included; 0 until it's approved
    used_by: int  # drafts by pages that use this design


class LaunchReport(BaseModel):
    campaign_id: uuid.UUID
    title: str
    status: LaunchStatus
    result_label: str
    pages_booked: int
    posts_published: int
    posts_pending: int
    pages_reporting: int  # pages that sent their post insights
    views: int
    reach: int
    shares: int
    valid_clicks: int
    conversions: int
    results: int
    plan: PlanOut
    spend: SpendOut
    remaining_budget_paise: int
    cost_per_result_paise: int | None
    cost_per_thousand_views_paise: int | None
    best_pages: list[PageResult]
    pages: list[PageResult]
    designs: list[DesignResult]
    waves: list[WaveResult]
    daily: list[DailyClicks]
    overlap_note: str


class QueueItem(BaseModel):
    booking_id: uuid.UUID
    campaign_id: uuid.UUID
    campaign_title: str
    business_name: str
    handle: str
    wave_name: str
    status: BookingStatus
    is_design: bool
    due_at: datetime | None = None
    amount_paise: int | None = None
    kind: str | None = None
    note: str | None = None


class InvoiceDueItem(BaseModel):
    """A finished campaign with work that isn't on an invoice yet."""

    campaign_id: uuid.UUID
    title: str
    business_name: str
    amount_paise: int


class FundingItem(BaseModel):
    campaign_id: uuid.UUID
    title: str
    business_name: str
    status: LaunchStatus
    plan_total_paise: int  # tax included
    owed_paise: int
    funded_paise: int


class LaunchQueue(BaseModel):
    drafts_to_review: list[QueueItem]
    posts_to_verify: list[QueueItem]
    metrics_to_confirm: list[QueueItem]
    bonuses_to_decide: list[QueueItem]
    payouts_due: list[QueueItem]
    disputes: list[QueueItem]
    funding: list[FundingItem]
    invoices_due: list[InvoiceDueItem]


class LaunchEarningsRow(BaseModel):
    booking_id: uuid.UUID
    is_design: bool
    campaign_title: str
    business_name: str
    wave_name: str
    status: BookingStatus
    base_paise: int
    bonus_paise: int
    bonus_status: BonusStatus | None
    earned_paise: int
    paid_paise: int
    upcoming_paise: int  # still to be earned if the page delivers (and earns the bonus)
    due_at: datetime | None


class LaunchEarnings(BaseModel):
    earned_paise: int
    paid_paise: int
    owed_paise: int
    upcoming_paise: int
    delivered_posts: int
    rows: list[LaunchEarningsRow]
