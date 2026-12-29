"""Import every model so Alembic autogenerate and relationship resolution see them all."""

from app.models.base import Base
from app.models.business import Branch, BranchStaff, Business
from app.models.campaign import Campaign, Deal, DealEvent
from app.models.code import OfferCode, Redemption
from app.models.finance import InfluencerPayout, Invoice, InvoiceCounter
from app.models.geo import City, Locality
from app.models.influencer import (
    AudienceAgeShare,
    AudienceCityShare,
    AudienceLocalityShare,
    InfluencerProfile,
    PortfolioImage,
)
from app.models.instagram import InstagramAccount
from app.models.launch import (
    LaunchBooking,
    LaunchCampaign,
    LaunchClick,
    LaunchLedgerEntry,
    LaunchLine,
    LaunchPayout,
    LaunchSubmission,
    LaunchWave,
    PageGroup,
)
from app.models.misc import AuditLog, JobRun, Lead, Notification, PlatformSetting
from app.models.payments import OnlinePayment
from app.models.updates import UpdateChannel
from app.models.user import PasswordResetToken, RefreshToken, User

__all__ = [
    "AudienceAgeShare",
    "AudienceCityShare",
    "AudienceLocalityShare",
    "AuditLog",
    "Base",
    "Branch",
    "BranchStaff",
    "Business",
    "Campaign",
    "City",
    "Deal",
    "DealEvent",
    "InfluencerPayout",
    "InfluencerProfile",
    "InstagramAccount",
    "Invoice",
    "InvoiceCounter",
    "JobRun",
    "LaunchBooking",
    "LaunchCampaign",
    "LaunchClick",
    "LaunchLedgerEntry",
    "LaunchLine",
    "LaunchPayout",
    "LaunchSubmission",
    "LaunchWave",
    "Lead",
    "Locality",
    "Notification",
    "OfferCode",
    "OnlinePayment",
    "PageGroup",
    "PasswordResetToken",
    "PlatformSetting",
    "PortfolioImage",
    "Redemption",
    "RefreshToken",
    "UpdateChannel",
    "User",
]
