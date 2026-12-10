"""Enumerations stored as VARCHAR + CHECK constraints (easy to migrate, unlike native PG enums)."""

from enum import StrEnum


class Role(StrEnum):
    admin = "admin"
    business_owner = "business_owner"
    business_staff = "business_staff"
    influencer = "influencer"


class BusinessCategory(StrEnum):
    cafe = "cafe"
    restaurant = "restaurant"
    bakery = "bakery"
    salon = "salon"
    gym = "gym"
    retail = "retail"
    other = "other"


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
    other = "other"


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
