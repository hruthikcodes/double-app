"""Industry playbooks and wave templates for Launch Campaigns (LocalPulse brief §2, §5, §7②).

Everything here is a *starting point* for the planner: the brand can change every number. Prices
shown to brands come from real page rates when enough pages list them (see `launch_planning`);
these defaults only fill the gap while the creator base grows.
"""

from dataclasses import dataclass, field

from app.models.enums import AccountType, BonusMetric, LaunchIndustry, LaunchObjective

# Usual base fee per page for one post + a 24-hour story, used when too few pages list a rate.
DEFAULT_BASE_PAISE: dict[AccountType, int] = {
    AccountType.influencer: 500_000,
    AccountType.meme_page: 350_000,
    AccountType.movie_page: 600_000,
    AccountType.city_page: 450_000,
    AccountType.auto_page: 500_000,
    AccountType.college_page: 300_000,
    AccountType.fashion_page: 450_000,
    AccountType.news_page: 500_000,
    AccountType.designer: 50_000,  # per design
}

ACCOUNT_TYPE_LABELS: dict[AccountType, str] = {
    AccountType.influencer: "Influencers",
    AccountType.meme_page: "Meme pages",
    AccountType.movie_page: "Movie and fan pages",
    AccountType.city_page: "City pages",
    AccountType.auto_page: "Automobile pages",
    AccountType.college_page: "College pages",
    AccountType.fashion_page: "Fashion and beauty pages",
    AccountType.news_page: "News and entertainment pages",
    AccountType.designer: "Meme designers",
}

ACCOUNT_TYPE_PROMOTES: dict[AccountType, str] = {
    AccountType.influencer: "Personal endorsements",
    AccountType.meme_page: "Humorous product promotions",
    AccountType.movie_page: "Trailers and movie releases",
    AccountType.city_page: "Local businesses and events",
    AccountType.auto_page: "New vehicle launches",
    AccountType.college_page: "Youth-focused campaigns",
    AccountType.fashion_page: "Cosmetics and clothing",
    AccountType.news_page: "Sponsored announcements",
    AccountType.designer: "Original memes for your pages to post",
}

DEFAULT_DELIVERABLES = (
    "One original post and a 24-hour Story with your tracking link. "
    "Get draft approval and label both as ads."
)
AD_DISCLOSURE_RULE = (
    "Label every post and Story as an ad (for example #ad or Paid partnership), as India's ASCI "
    "guidelines require."
)


DESIGN_DELIVERABLES = (
    "One original design, ready to post (up to 4 images). Once it's approved, the campaign's pages "
    "can post it."
)
DESIGN_RIGHTS_RULE = (
    "Make it yourself. Only use photos, film stills, music and logos you made, have a licence for, "
    "or were given by the brand."
)


def bonus_for_base(base_paise: int) -> int:
    """Suggested performance bonus: about a seventh of the base fee, to the nearest ₹50.

    ₹3,500 → ₹500 (the brief's example), ₹6,000 → ₹850, ₹3,000 → ₹450.
    """
    step = 5_000  # ₹50
    return (base_paise + 7 * step // 2) // (7 * step) * step


@dataclass(frozen=True)
class IndustryTemplate:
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
    mix: dict[AccountType, int]  # share of the creator budget, in basis points (sums to 10000)
    deliverables: str = DEFAULT_DELIVERABLES
    guidelines: list[str] = field(default_factory=list)
    note: str | None = None


NO_FAKE_REACTIONS = (
    "Use authorised promotional material and original humour. Never fabricate public reactions, "
    "reviews or testimonials."
)

TEMPLATES: dict[LaunchIndustry, IndustryTemplate] = {
    LaunchIndustry.movie: IndustryTemplate(
        industry=LaunchIndustry.movie,
        label="Movie",
        creative_idea="Relatable memes around opening weekend",
        measurement="Ticket-link clicks",
        result_label="valid ticket-link clicks",
        objective=LaunchObjective.traffic,
        bonus_metric=BonusMetric.link_clicks,
        bonus_threshold=100,
        bonus_window_hours=24,
        example_title="Telugu film · Opening weekend",
        example_brief=(
            "The group chat that takes three days to pick a showtime. Use the approved release "
            "date and booking link."
        ),
        mix={
            AccountType.meme_page: 5300,
            AccountType.movie_page: 2300,
            AccountType.college_page: 1200,
            AccountType.city_page: 1200,
        },
        guidelines=[NO_FAKE_REACTIONS, "Don't post spoilers or leaked footage."],
    ),
    LaunchIndustry.automobile: IndustryTemplate(
        industry=LaunchIndustry.automobile,
        label="Car launch",
        creative_idea="Humorous family car-buying situations",
        measurement="Confirmed test drives",
        result_label="confirmed test drives",
        objective=LaunchObjective.conversions,
        bonus_metric=BonusMetric.conversions,
        bonus_threshold=3,
        bonus_window_hours=168,
        example_title="New compact SUV · Launch week",
        example_brief=(
            "The family debate about which car to buy, settled by a test drive. Show the "
            "approved launch price and booking link."
        ),
        mix={
            AccountType.auto_page: 4000,
            AccountType.meme_page: 3000,
            AccountType.city_page: 2000,
            AccountType.news_page: 1000,
        },
        guidelines=[
            NO_FAKE_REACTIONS,
            "Only quote prices, mileage and features from the brand's approved sheet.",
        ],
    ),
    LaunchIndustry.cosmetics: IndustryTemplate(
        industry=LaunchIndustry.cosmetics,
        label="Cosmetics",
        creative_idea="Relatable beauty and lifestyle memes",
        measurement="Verified purchases",
        result_label="verified purchases",
        objective=LaunchObjective.conversions,
        bonus_metric=BonusMetric.conversions,
        bonus_threshold=10,
        bonus_window_hours=72,
        example_title="Monsoon skincare range",
        example_brief="The 'it's humid again' morning routine, fixed in one step.",
        mix={
            AccountType.fashion_page: 5000,
            AccountType.meme_page: 2500,
            AccountType.influencer: 2500,
        },
        guidelines=[
            NO_FAKE_REACTIONS,
            "No before/after claims or medical claims beyond what the brand has approved.",
        ],
    ),
    LaunchIndustry.restaurant: IndustryTemplate(
        industry=LaunchIndustry.restaurant,
        label="Restaurant",
        creative_idea="Food and friendship memes",
        measurement="Redeemed coupons",
        result_label="redeemed coupons",
        objective=LaunchObjective.conversions,
        bonus_metric=BonusMetric.conversions,
        bonus_threshold=20,
        bonus_window_hours=72,
        example_title="New outlet opening",
        example_brief="The friend who always says 'just one more plate'.",
        mix={
            AccountType.city_page: 4000,
            AccountType.meme_page: 3000,
            AccountType.influencer: 3000,
        },
        note=(
            "For one café or restaurant, Local Promotions usually works better: customers get "
            "one-time codes and creators earn a commission on every verified bill."
        ),
    ),
    LaunchIndustry.fashion: IndustryTemplate(
        industry=LaunchIndustry.fashion,
        label="Fashion",
        creative_idea="College and outfit-related humour",
        measurement="Completed orders",
        result_label="completed orders",
        objective=LaunchObjective.conversions,
        bonus_metric=BonusMetric.conversions,
        bonus_threshold=10,
        bonus_window_hours=72,
        example_title="Festive collection drop",
        example_brief="When the whole class turns up in the same outfit for the fest.",
        mix={
            AccountType.fashion_page: 4000,
            AccountType.college_page: 3000,
            AccountType.meme_page: 3000,
        },
    ),
    LaunchIndustry.event: IndustryTemplate(
        industry=LaunchIndustry.event,
        label="Event",
        creative_idea="Weekend plan memes",
        measurement="Ticket purchases",
        result_label="ticket purchases",
        objective=LaunchObjective.conversions,
        bonus_metric=BonusMetric.conversions,
        bonus_threshold=10,
        bonus_window_hours=48,
        example_title="Weekend music festival",
        example_brief="Every friend group's 'we should do something this weekend' chat.",
        mix={
            AccountType.city_page: 4000,
            AccountType.meme_page: 4000,
            AccountType.college_page: 2000,
        },
    ),
    LaunchIndustry.app: IndustryTemplate(
        industry=LaunchIndustry.app,
        label="Mobile app",
        creative_idea="Everyday problems solved by the app",
        measurement="Verified installs",
        result_label="verified installs",
        objective=LaunchObjective.conversions,
        bonus_metric=BonusMetric.conversions,
        bonus_threshold=50,
        bonus_window_hours=72,
        example_title="App launch week",
        example_brief="The everyday annoyance the app makes disappear.",
        mix={
            AccountType.meme_page: 5000,
            AccountType.college_page: 2500,
            AccountType.news_page: 2500,
        },
    ),
    LaunchIndustry.other: IndustryTemplate(
        industry=LaunchIndustry.other,
        label="Something else",
        creative_idea="Original, relatable posts about the product",
        measurement="Link clicks",
        result_label="valid link clicks",
        objective=LaunchObjective.awareness,
        bonus_metric=BonusMetric.link_clicks,
        bonus_threshold=100,
        bonus_window_hours=24,
        example_title="Product launch",
        example_brief="Show the everyday moment where the product helps.",
        mix={AccountType.meme_page: 5000, AccountType.influencer: 5000},
    ),
}


@dataclass(frozen=True)
class WaveStep:
    day_offset: int  # days from the launch date (negative = before)
    name: str
    brief: str
    weight: int  # share of the budget for this wave, in percent


@dataclass(frozen=True)
class WaveTemplate:
    key: str
    label: str
    steps: list[WaveStep]


WAVE_TEMPLATES: dict[str, WaveTemplate] = {
    "single": WaveTemplate(
        "single",
        "One drop",
        [WaveStep(0, "Main drop", "Everyone posts in the same window.", 100)],
    ),
    "movie_release": WaveTemplate(
        "movie_release",
        "Movie release (5 waves)",
        [
            WaveStep(-15, "Announcement memes", "Build curiosity: the release date is out.", 10),
            WaveStep(-7, "Trailer-related content", "Riff on the official trailer.", 15),
            WaveStep(-3, "Advance booking promotions", "Push advance bookings.", 25),
            WaveStep(0, "Opening-day promotions", "It's out today: book a show.", 35),
            WaveStep(3, "Weekend booking reminders", "Remind people who haven't gone yet.", 15),
        ],
    ),
    "product_launch": WaveTemplate(
        "product_launch",
        "Product launch (3 waves)",
        [
            WaveStep(-7, "Teaser", "Something new is coming.", 25),
            WaveStep(0, "Launch day", "It's here: show the product.", 50),
            WaveStep(7, "Follow-up", "Keep it going after launch.", 25),
        ],
    ),
}


def bonus_condition(
    metric: BonusMetric, threshold: int | None, window_hours: int, result_label: str | None = None
) -> str | None:
    """'100 valid ticket-link clicks in 24 hours after posting' — shown before a page accepts."""
    if metric == BonusMetric.none or not threshold:
        return None
    if window_hours > 24 and window_hours % 24 == 0:
        window = f"{window_hours // 24} days"
    else:
        window = f"{window_hours} hours"
    default = "valid link clicks" if metric == BonusMetric.link_clicks else "confirmed results"
    label = (result_label or default).strip()
    if threshold == 1 and label.endswith("s"):
        label = label[:-1]
    return f"{threshold:,} {label} in {window} after posting"
