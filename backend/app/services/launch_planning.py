"""Plan a Launch Campaign: industry playbooks and a recommended page mix for a budget (brief §2).

"Recommend a mix" splits the creator part of the budget across waves (by the wave weights) and
page types (by the industry's mix), prices each page at the median rate matching pages ask (or a
starting price while too few list one), and adds the suggested bonus. It never goes over budget:
creator spend plus NextBanyan's fee always fits.
"""

import statistics
from dataclasses import dataclass

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import InfluencerProfile
from app.models.enums import AccountType, ContentRating
from app.schemas.launch import (
    AccountTypeOut,
    IndustryTemplateOut,
    LaunchTemplatesOut,
    PlanOut,
    RecommendationOut,
    RecommendedLine,
    RecommendIn,
    TemplateLine,
    WaveStepOut,
    WaveTemplateOut,
)
from app.services import platform_settings
from app.services.launch_fees import PlanLine, creator_budget, plan_totals, rupees
from app.services.launch_matching import eligible_pages
from app.services.launch_templates import (
    ACCOUNT_TYPE_LABELS,
    ACCOUNT_TYPE_PROMOTES,
    AD_DISCLOSURE_RULE,
    DEFAULT_BASE_PAISE,
    TEMPLATES,
    WAVE_TEMPLATES,
    bonus_for_base,
)

PAYMENT_TERMS = "Base fee within 48 hours of verification. Bonus after results are confirmed."
DESIGN_PAYMENT_TERMS = "Your fee is paid within 48 hours of the brand approving your design."
MIN_RATES_FOR_PRICE = 3  # pages listing a rate before their median replaces the starting price
MAX_PAGES_PER_LINE = 500
DESIGN_BUDGET_SHARE = 10  # percent of a wave's creator budget, when designers are included
MAX_RECOMMENDED_DESIGNS = 5  # per wave; the brand can ask for more


@dataclass(frozen=True)
class Supply:
    count: int
    median_rate_paise: int | None


def supply(
    db: Session,
    account_types: list[AccountType],
    languages: list[str],
    max_rating: ContentRating,
) -> dict[AccountType, Supply]:
    """How many bookable pages of each type exist today, and what they usually charge."""
    out: dict[AccountType, Supply] = {}
    for account_type in account_types:
        stmt = eligible_pages(languages, max_rating, account_type)
        count = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
        rates = [
            r
            for r in db.scalars(
                stmt.with_only_columns(InfluencerProfile.rate_post_paise).where(
                    InfluencerProfile.rate_post_paise.is_not(None),
                    InfluencerProfile.rate_post_paise > 0,
                )
            )
            if r
        ]
        median = None
        if len(rates) >= MIN_RATES_FOR_PRICE:
            median = round(statistics.median(rates) / 10_000) * 10_000  # nearest ₹100
        out[account_type] = Supply(count, median or None)
    return out


def plan_out(totals: object) -> PlanOut:
    return PlanOut.model_validate(totals, from_attributes=True)


def templates_out(db: Session) -> LaunchTemplatesOut:
    settings = platform_settings.get_all(db)
    return LaunchTemplatesOut(
        fee_bps=settings["launch_fee_bps"],
        offer_expiry_hours=settings["launch_offer_expiry_hours"],
        disclosure_rule=AD_DISCLOSURE_RULE,
        payment_terms=PAYMENT_TERMS,
        industries=[
            IndustryTemplateOut(
                industry=t.industry,
                label=t.label,
                creative_idea=t.creative_idea,
                measurement=t.measurement,
                result_label=t.result_label,
                objective=t.objective,
                bonus_metric=t.bonus_metric,
                bonus_threshold=t.bonus_threshold,
                bonus_window_hours=t.bonus_window_hours,
                example_title=t.example_title,
                example_brief=t.example_brief,
                deliverables=t.deliverables,
                guidelines=[*t.guidelines, AD_DISCLOSURE_RULE],
                note=t.note,
                mix=[
                    TemplateLine(
                        account_type=account_type,
                        label=ACCOUNT_TYPE_LABELS[account_type],
                        share_bps=share,
                        base_paise=DEFAULT_BASE_PAISE[account_type],
                        bonus_paise=bonus_for_base(DEFAULT_BASE_PAISE[account_type]),
                    )
                    for account_type, share in t.mix.items()
                ],
            )
            for t in TEMPLATES.values()
        ],
        wave_templates=[
            WaveTemplateOut(
                key=w.key,
                label=w.label,
                steps=[
                    WaveStepOut(
                        day_offset=s.day_offset, name=s.name, brief=s.brief, weight=s.weight
                    )
                    for s in w.steps
                ],
            )
            for w in WAVE_TEMPLATES.values()
        ],
        account_types=[
            AccountTypeOut(
                value=a,
                label=ACCOUNT_TYPE_LABELS[a],
                promotes=ACCOUNT_TYPE_PROMOTES[a],
                default_base_paise=DEFAULT_BASE_PAISE[a],
                is_design=a == AccountType.designer,
            )
            for a in AccountType
        ],
    )


def _designs_for(wave_budget: int, price: int) -> int:
    """How many designs to suggest: a tenth of the wave's budget, at least one if it's affordable,
    never more than a quarter of the money."""
    if price * 4 > wave_budget:
        return 0
    return min(MAX_RECOMMENDED_DESIGNS, max(1, wave_budget * DESIGN_BUDGET_SHARE // 100 // price))


def recommend(db: Session, data: RecommendIn, fee_bps: int) -> RecommendationOut:
    template = TEMPLATES[data.industry]
    mix = sorted(template.mix.items(), key=lambda kv: -kv[1])
    types = [t for t, _ in mix]
    wanted = [*types, AccountType.designer] if data.include_designers else types
    stock = supply(db, wanted, [lang.value for lang in data.languages], data.max_content_rating)
    price = {t: stock[t].median_rate_paise or DEFAULT_BASE_PAISE[t] for t in wanted}
    bonus = {t: bonus_for_base(price[t]) if data.include_bonus else 0 for t in types}
    per_page = {t: price[t] + bonus[t] for t in types}

    creator_total = creator_budget(data.budget_paise, fee_bps)
    total_weight = sum(data.wave_weights)
    lines: list[RecommendedLine] = []
    capped = False
    for wave, weight in enumerate(data.wave_weights):
        if weight == 0:
            continue
        wave_budget = creator_total * weight // total_weight
        if data.include_designers:
            designer = AccountType.designer
            designs = _designs_for(wave_budget, price[designer])
            wave_budget -= designs * price[designer]
            if designs:
                lines.append(
                    RecommendedLine(
                        wave=wave,
                        account_type=designer,
                        label=ACCOUNT_TYPE_LABELS[designer],
                        pages_needed=designs,
                        base_paise=price[designer],
                        bonus_paise=0,
                        available_pages=stock[designer].count,
                        price_source="rates" if stock[designer].median_rate_paise else "default",
                    )
                )
        counts = {t: (wave_budget * share // 10_000) // per_page[t] for t, share in mix}
        left = wave_budget - sum(counts[t] * per_page[t] for t in types)
        topped_up = True
        while topped_up:  # spend what rounding left over, biggest share first
            topped_up = False
            for t in types:
                if per_page[t] <= left and counts[t] < MAX_PAGES_PER_LINE:
                    counts[t] += 1
                    left -= per_page[t]
                    topped_up = True
                    break
        for t in types:
            if counts[t] > MAX_PAGES_PER_LINE:
                counts[t] = MAX_PAGES_PER_LINE
                capped = True
            if counts[t]:
                lines.append(
                    RecommendedLine(
                        wave=wave,
                        account_type=t,
                        label=ACCOUNT_TYPE_LABELS[t],
                        pages_needed=counts[t],
                        base_paise=price[t],
                        bonus_paise=bonus[t],
                        available_pages=stock[t].count,
                        price_source="rates" if stock[t].median_rate_paise else "default",
                    )
                )

    totals = plan_totals(
        (
            PlanLine(
                line.pages_needed,
                line.base_paise,
                line.bonus_paise,
                is_design=line.account_type == AccountType.designer,
            )
            for line in lines
        ),
        fee_bps,
    )
    notes: list[str] = []
    if not any(line.account_type in types for line in lines):
        cheapest = min(per_page.values())
        notes.append(
            f"{rupees(data.budget_paise)} doesn't cover one page at today's prices: the cheapest "
            f"page here costs {rupees(totals_for_one(cheapest, fee_bps))} including NextBanyan's "
            "fee."
        )
    for t in wanted:
        needed = max((line.pages_needed for line in lines if line.account_type == t), default=0)
        have = stock[t].count
        if needed > have:
            label = ACCOUNT_TYPE_LABELS[t].lower()
            if have == 0:
                found = f"No verified {label} match yet"
            elif have == 1:
                found = f"1 verified {label.removesuffix('s')} matches today"
            else:
                found = f"{have} verified {label} match today"
            notes.append(
                f"{found}; a wave here needs {needed}. The NextBanyan team can onboard more before "
                "launch, and you can send more offers as pages join."
            )
    from_rates = [ACCOUNT_TYPE_LABELS[t].lower() for t in wanted if stock[t].median_rate_paise]
    from_defaults = [
        ACCOUNT_TYPE_LABELS[t].lower() for t in wanted if not stock[t].median_rate_paise
    ]
    if from_rates:
        notes.append(f"Prices for {', '.join(from_rates)} are what matching pages usually charge.")
    if from_defaults:
        notes.append(
            f"Prices for {', '.join(from_defaults)} are NextBanyan's starting prices until more "
            "pages list their rates."
        )
    if capped:
        notes.append(f"Lines are capped at {MAX_PAGES_PER_LINE} pages; add another wave for more.")
    if template.note:
        notes.append(template.note)
    return RecommendationOut(fee_bps=fee_bps, lines=lines, plan=plan_out(totals), notes=notes)


def totals_for_one(per_page_paise: int, fee_bps: int) -> int:
    return plan_totals([PlanLine(1, per_page_paise, 0)], fee_bps).total_paise
