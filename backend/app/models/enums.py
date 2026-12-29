"""Enumerations stored as VARCHAR + CHECK constraints (easy to migrate, unlike native PG enums)."""

from enum import StrEnum


class Role(StrEnum):
    admin = "admin"
    business_owner = "business_owner"
    business_staff = "business_staff"
    influencer = "influencer"


class ChannelKind(StrEnum):
    """Where notifications can go besides the app."""

    email = "email"
    whatsapp = "whatsapp"


class BusinessCategory(StrEnum):
    # Local businesses (Local Promotions: branches, codes, commission per bill)
    cafe = "cafe"
    restaurant = "restaurant"
    bakery = "bakery"
    salon = "salon"
    gym = "gym"
    retail = "retail"
    # Brands and agencies (Launch Campaigns: many pages at once, no branches needed)
    film = "film"  # production house / film distributor
    agency = "agency"  # PR or marketing agency running campaigns for clients
    automobile = "automobile"
    beauty = "beauty"  # cosmetics and beauty
    fashion = "fashion"
    events = "events"
    app = "app"  # mobile apps and startups
    other = "other"


# Categories that usually run Launch Campaigns only, so onboarding doesn't ask for a branch.
BRAND_CATEGORIES = frozenset(
    {
        BusinessCategory.film,
        BusinessCategory.agency,
        BusinessCategory.automobile,
        BusinessCategory.beauty,
        BusinessCategory.fashion,
        BusinessCategory.events,
        BusinessCategory.app,
    }
)


class BusinessStatus(StrEnum):
    active = "active"
    suspended = "suspended"


class PricingPlan(StrEnum):
    per_bill = "per_bill"
    subscription = "subscription"


class Platform(StrEnum):
    instagram = "instagram"
    youtube = "youtube"
    other = "other"


class Niche(StrEnum):
    food = "food"
    lifestyle = "lifestyle"
    fitness = "fitness"
    fashion = "fashion"
    tech = "tech"
    family = "family"
    movies = "movies"
    comedy = "comedy"
    auto = "auto"
    beauty = "beauty"
    news = "news"
    education = "education"
    other = "other"


class AccountType(StrEnum):
    """What kind of account a creator runs. Launch Campaigns book pages by type."""

    influencer = "influencer"  # personal creator: endorsements with their face
    meme_page = "meme_page"  # humorous promotions; owners often stay anonymous
    movie_page = "movie_page"  # movie fan and film updates pages
    city_page = "city_page"  # city / local news and events pages
    auto_page = "auto_page"  # cars and bikes
    college_page = "college_page"  # campus and youth pages
    fashion_page = "fashion_page"  # fashion and beauty
    news_page = "news_page"  # news and entertainment
    # Makes the memes; pages post them. Paid per approved design, in Launch Campaigns only.
    designer = "designer"


class Language(StrEnum):
    telugu = "telugu"
    hindi = "hindi"
    english = "english"
    tamil = "tamil"
    kannada = "kannada"
    malayalam = "malayalam"
    marathi = "marathi"
    bengali = "bengali"
    gujarati = "gujarati"
    punjabi = "punjabi"
    urdu = "urdu"


class ContentRating(StrEnum):
    """How edgy a page's humour is. Brands set the most they accept (family < general < mature)."""

    family = "family"
    general = "general"
    mature = "mature"


CONTENT_RATING_ORDER: dict[str, int] = {"family": 0, "general": 1, "mature": 2}


class VerificationStatus(StrEnum):
    pending = "pending"
    verified = "verified"
    rejected = "rejected"


class AgeBracket(StrEnum):
    a13_17 = "13-17"
    a18_24 = "18-24"
    a25_34 = "25-34"
    a35_44 = "35-44"
    a45_plus = "45+"


class CampaignStatus(StrEnum):
    draft = "draft"
    active = "active"
    paused = "paused"
    completed = "completed"
    cancelled = "cancelled"


class DealStatus(StrEnum):
    proposed = "proposed"
    countered = "countered"
    accepted = "accepted"
    declined = "declined"
    withdrawn = "withdrawn"
    ended = "ended"


class DealEventType(StrEnum):
    proposed = "proposed"
    countered = "countered"
    accepted = "accepted"
    declined = "declined"
    withdrawn = "withdrawn"
    ended = "ended"


class CodeStatus(StrEnum):
    issued = "issued"
    redeemed = "redeemed"
    expired = "expired"
    void = "void"


class RedemptionStatus(StrEnum):
    pending = "pending"
    verified = "verified"
    refunded = "refunded"
    rejected = "rejected"
    flagged = "flagged"


class InvoiceStatus(StrEnum):
    draft = "draft"
    issued = "issued"
    paid = "paid"
    void = "void"


class LeadStatus(StrEnum):
    new = "new"
    contacted = "contacted"
    closed = "closed"


# ---- Launch Campaigns ---------------------------------------------------------------------------


class LaunchIndustry(StrEnum):
    movie = "movie"
    automobile = "automobile"
    cosmetics = "cosmetics"
    restaurant = "restaurant"
    fashion = "fashion"
    event = "event"
    app = "app"
    other = "other"


class LaunchObjective(StrEnum):
    awareness = "awareness"
    traffic = "traffic"  # clicks to a link (e.g. ticket booking)
    conversions = "conversions"  # confirmed sales, test drives, installs…


class BonusMetric(StrEnum):
    none = "none"
    link_clicks = "link_clicks"  # valid clicks on the page's tracking link, counted by NextBanyan
    conversions = "conversions"  # results the brand confirms (purchases, test drives, installs)


class PaymentStatus(StrEnum):
    """An online payment page at Razorpay."""

    open = "open"
    paid = "paid"
    cancelled = "cancelled"
    expired = "expired"


class LaunchStatus(StrEnum):
    draft = "draft"
    active = "active"
    completed = "completed"
    cancelled = "cancelled"


class BookingStatus(StrEnum):
    """One page's part in one wave: offer → accept → draft → approval → post → verified."""

    offered = "offered"
    declined = "declined"
    expired = "expired"
    withdrawn = "withdrawn"
    accepted = "accepted"
    submitted = "submitted"  # draft waiting for the brand
    changes_requested = "changes_requested"
    approved = "approved"
    published = "published"  # page sent the post link; NextBanyan checks it
    verified = "verified"  # delivery verified: base fee payable within 48 hours
    completed = "completed"  # bonus decided too
    cancelled = "cancelled"


BOOKING_OPEN_OFFER = frozenset({BookingStatus.offered})
BOOKING_IN_PROGRESS = frozenset(
    {
        BookingStatus.accepted,
        BookingStatus.submitted,
        BookingStatus.changes_requested,
        BookingStatus.approved,
        BookingStatus.published,
    }
)
BOOKING_DELIVERED = frozenset({BookingStatus.verified, BookingStatus.completed})
BOOKING_COMMITTED = BOOKING_IN_PROGRESS | BOOKING_DELIVERED  # page said yes and hasn't dropped out
BOOKING_LIVE = BOOKING_OPEN_OFFER | BOOKING_COMMITTED  # holds a slot on its line


class SubmissionStatus(StrEnum):
    pending = "pending"
    approved = "approved"
    changes_requested = "changes_requested"


class BonusStatus(StrEnum):
    pending = "pending"  # results still coming in
    earned = "earned"
    missed = "missed"
    held = "held"  # suspicious engagement: waiting for the NextBanyan team


class PayoutKind(StrEnum):
    base = "base"
    bonus = "bonus"


class LedgerKind(StrEnum):
    funding = "funding"  # money the brand paid NextBanyan for the campaign
    refund = "refund"  # unspent budget NextBanyan returned
