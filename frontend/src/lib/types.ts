/** API types mirroring backend/app/schemas. Money is integer paise; percentages are basis points. */

export type Role = "admin" | "business_owner" | "business_staff" | "influencer";
export type BusinessCategory = "cafe" | "restaurant" | "bakery" | "salon" | "gym" | "retail" | "other";
export type BusinessStatus = "active" | "suspended";
export type PricingPlan = "per_bill" | "subscription";
export type Platform = "instagram" | "youtube" | "other";
export type Niche = "food" | "lifestyle" | "fitness" | "fashion" | "tech" | "family" | "other";
export type VerificationStatus = "pending" | "verified" | "rejected";
export type AgeBracket = "13-17" | "18-24" | "25-34" | "35-44" | "45+";

export const AGE_BRACKETS: AgeBracket[] = ["13-17", "18-24", "25-34", "35-44", "45+"];
export const NICHES: { value: Niche; label: string }[] = [
  { value: "food", label: "Food" },
  { value: "lifestyle", label: "Lifestyle" },
  { value: "fitness", label: "Fitness" },
  { value: "fashion", label: "Fashion" },
  { value: "tech", label: "Tech" },
  { value: "family", label: "Family" },
  { value: "other", label: "Other" },
];
export const CATEGORIES: { value: BusinessCategory; label: string }[] = [
  { value: "cafe", label: "Café" },
  { value: "restaurant", label: "Restaurant" },
  { value: "bakery", label: "Bakery" },
  { value: "salon", label: "Salon" },
  { value: "gym", label: "Gym" },
  { value: "retail", label: "Retail shop" },
  { value: "other", label: "Other" },
];
export const PLATFORMS: { value: Platform; label: string }[] = [
  { value: "instagram", label: "Instagram" },
  { value: "youtube", label: "YouTube" },
  { value: "other", label: "Other" },
];

export type Page<T> = { items: T[]; total: number; page: number; page_size: number };

export type User = {
  id: string;
  email: string;
  full_name: string;
  phone: string | null;
  role: Role;
  is_active: boolean;
  last_login_at: string | null;
  created_at: string;
};

export type Me = {
  user: User;
  business: { id: string; name: string; category: BusinessCategory; status: BusinessStatus; branch_count: number } | null;
  influencer: {
    id: string;
    handle: string;
    display_name: string;
    verification_status: VerificationStatus;
    submitted_at: string | null;
    has_audience: boolean;
  } | null;
  staff_branches: { id: string; name: string; business_id: string; business_name: string; locality_name: string }[];
  unread_notifications: number;
};

export type City = { id: string; name: string; state: string };
export type Locality = { id: string; name: string; city_id: string; lat: number | null; lng: number | null; city: City };

export type Branch = {
  id: string;
  business_id: string;
  name: string;
  address: string;
  locality: Locality;
  pricing_plan: PricingPlan;
  is_active: boolean;
  created_at: string;
};

export type Business = {
  id: string;
  owner_user_id: string;
  name: string;
  category: BusinessCategory;
  description: string | null;
  logo_url: string | null;
  gstin: string | null;
  status: BusinessStatus;
  created_at: string;
  branches: Branch[];
};

export type Staff = {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  last_login_at: string | null;
  branch_ids: string[];
};

export type Audience = {
  cities: { city_id: string; city_name: string; share_bps: number }[];
  localities: { locality_id: string; locality_name: string; city_id: string; city_name: string; share_bps: number }[];
  ages: { bracket: AgeBracket; share_bps: number }[];
};

export type InfluencerProfile = {
  id: string;
  user_id: string;
  display_name: string;
  handle: string;
  platform: Platform;
  profile_url: string | null;
  niches: Niche[];
  follower_count: number;
  bio: string | null;
  avatar_url: string | null;
  home_city: City | null;
  verification_status: VerificationStatus;
  verification_note: string | null;
  has_insights: boolean;
  submitted_at: string | null;
  verified_at: string | null;
  created_at: string;
  audience: Audience;
};

export type AdminInfluencer = InfluencerProfile & { user_email: string; user_full_name: string };
export type AdminInfluencerListItem = {
  id: string;
  display_name: string;
  handle: string;
  platform: Platform;
  follower_count: number;
  niches: Niche[];
  verification_status: VerificationStatus;
  submitted_at: string | null;
  created_at: string;
  user_email: string;
};

export type AdminBusinessListItem = {
  id: string;
  name: string;
  category: BusinessCategory;
  status: BusinessStatus;
  owner_email: string;
  owner_name: string;
  branch_count: number;
  campaign_count: number;
  created_at: string;
};

export type Notification = {
  id: string;
  type: string;
  title: string;
  body: string;
  link: string | null;
  read_at: string | null;
  created_at: string;
};

export type CampaignStatus = "draft" | "active" | "paused" | "completed" | "cancelled";
export type DealStatus = "proposed" | "countered" | "accepted" | "declined" | "withdrawn" | "ended";

export type CampaignBranch = { id: string; name: string; address: string; locality_name: string; is_active: boolean };

export type Campaign = {
  id: string;
  business_id: string;
  business_name: string;
  is_managed: boolean;
  title: string;
  offer_text: string;
  terms: string | null;
  target_city: City;
  target_localities: { id: string; name: string }[];
  target_age_brackets: AgeBracket[];
  niches: Niche[];
  default_commission_bps: number;
  budget_paise: number;
  min_bill_paise: number | null;
  max_redemptions: number | null;
  code_expiry_hours: number;
  require_phone: boolean;
  refund_window_days: number;
  double_fee_per_bill_paise: number;
  double_fee_cap_paise: number | null;
  starts_at: string;
  ends_at: string;
  status: CampaignStatus;
  branches: CampaignBranch[];
  deal_counts: Partial<Record<DealStatus, number>>;
  can_issue_codes: boolean;
  issue_block_reason: string | null;
  created_at: string;
  updated_at: string;
};

export type CampaignListItem = {
  id: string;
  business_id: string;
  business_name: string;
  is_managed: boolean;
  title: string;
  offer_text: string;
  status: CampaignStatus;
  starts_at: string;
  ends_at: string;
  default_commission_bps: number;
  budget_paise: number;
  accepted_deals: number;
  open_proposals: number;
  created_at: string;
};

export type MatchResult = {
  influencer_id: string;
  handle: string;
  display_name: string;
  platform: Platform;
  follower_count: number;
  niches: Niche[];
  avatar_url: string | null;
  score: number;
  breakdown: { locality: number; city: number; age: number; niche: number; performance: number };
  reasons: string[];
  explanation: string;
  locality_share_bps: number;
  city_share_bps: number;
  age_share_bps: number;
  past_campaigns: number;
  verified_bills: number;
  existing_deal: { id: string; status: DealStatus } | null;
};

export type Deal = {
  id: string;
  status: DealStatus;
  commission_bps: number;
  budget_paise: number | null;
  message: string | null;
  slug: string | null;
  offer_url: string | null;
  accepted_at: string | null;
  ended_at: string | null;
  awaiting: "business" | "influencer" | null;
  campaign: {
    id: string;
    title: string;
    offer_text: string;
    terms: string | null;
    business_id: string;
    business_name: string;
    status: CampaignStatus;
    is_managed: boolean;
    starts_at: string;
    ends_at: string;
    default_commission_bps: number;
    budget_paise: number;
    branch_areas: string[];
  };
  influencer: {
    id: string;
    handle: string;
    display_name: string;
    follower_count: number;
    avatar_url: string | null;
    niches: Niche[];
  };
  created_at: string;
  updated_at: string;
};

export type DealEvent = {
  id: string;
  type: "proposed" | "countered" | "accepted" | "declined" | "withdrawn" | "ended";
  actor_name: string | null;
  actor_side: "business" | "influencer" | "admin" | "system";
  payload: { commission_bps?: number; budget_paise?: number | null; message?: string | null; reason?: string; previous?: { commission_bps: number; budget_paise: number | null } };
  created_at: string;
};

export type DealDetail = Deal & { events: DealEvent[] };

export type CodeStatus = "issued" | "redeemed" | "expired" | "void";
export type RedemptionStatus = "pending" | "verified" | "refunded" | "rejected" | "flagged";

export type Offer = {
  slug: string;
  title: string;
  offer_text: string;
  terms: string | null;
  business: { name: string; category: BusinessCategory; logo_url: string | null };
  branches: { name: string; address: string; locality_name: string; city_name: string }[];
  influencer: { handle: string; display_name: string; avatar_url: string | null; platform: Platform };
  starts_at: string;
  ends_at: string;
  code_expiry_hours: number;
  require_phone: boolean;
  min_bill_paise: number | null;
  available: boolean;
  unavailable_reason: string | null;
  message: string | null;
};

export type IssuedCode = { code: string; status: CodeStatus; issued_at: string; expires_at: string; redeemed_at?: string | null };

export type RedeemBranch = { id: string; name: string; business_id: string; business_name: string; locality_name: string };

export type CodeLookup = {
  code: string;
  code_status: CodeStatus;
  issued_at: string;
  expires_at: string;
  business_name: string;
  campaign_title: string;
  offer_text: string;
  terms: string | null;
  influencer_handle: string;
  influencer_name: string;
  min_bill_paise: number | null;
  commission_bps: number;
};

export type Redemption = {
  id: string;
  code: string;
  deal_id: string;
  campaign_id: string;
  campaign_title: string;
  business_name: string;
  branch_id: string;
  branch_name: string;
  influencer_handle: string;
  redeemed_by_name: string | null;
  bill_number: string;
  bill_amount_paise: number;
  commission_bps: number;
  commission_paise: number;
  double_fee_paise: number;
  pricing_plan: PricingPlan;
  status: RedemptionStatus;
  flag_reasons: string[];
  code_issued_at: string;
  created_at: string;
  verified_at: string | null;
  refunded_at: string | null;
  rejected_at: string | null;
  refund_deadline: string;
  can_refund: boolean;
  notes: string | null;
};

export const FLAG_LABELS: Record<string, string> = {
  repeat_phone: "Same phone number redeemed before in this campaign",
  fast_redeem: "Redeemed within a minute of getting the code",
  staff_velocity: "Staff member redeemed many codes in 10 minutes",
  high_bill: "Bill is more than 5× this campaign's median",
};

// ---- Reports, settlements, invoices (Phase 5) ----

export type Metrics = {
  codes_issued: number;
  redemptions: number;
  pending: number;
  verified_bills: number;
  refunded: number;
  sales_paise: number;
  commission_paise: number;
  double_fee_paise: number;
  cost_per_bill_paise: number | null;
  conversion_bps: number | null;
};

export type CampaignReportRow = {
  campaign_id: string;
  title: string;
  status: CampaignStatus;
  is_managed: boolean;
  metrics: Metrics;
};

export type InfluencerReportRow = {
  influencer_id: string;
  handle: string;
  display_name: string;
  metrics: Metrics;
  worth_booking_again: boolean;
};

export type DailyPoint = { date: string; verified_bills: number; sales_paise: number };

export type BusinessReport = {
  business_id: string;
  business_name: string;
  campaign_id: string | null;
  active_campaigns: number;
  totals: Metrics;
  campaigns: CampaignReportRow[];
  influencers: InfluencerReportRow[];
  daily: DailyPoint[];
};

export type InfluencerDealRow = {
  deal_id: string;
  campaign_id: string;
  campaign_title: string;
  business_id: string;
  business_name: string;
  status: DealStatus;
  commission_bps: number;
  offer_url: string | null;
  metrics: Metrics;
};

export type BusinessBalance = {
  business_id: string;
  business_name: string;
  earned_paise: number;
  paid_paise: number;
  confirmed_paise: number;
  outstanding_paise: number;
};

export type InfluencerReport = {
  influencer_id: string;
  handle: string;
  totals: Metrics;
  deals_by_status: Partial<Record<DealStatus, number>>;
  deals: InfluencerDealRow[];
  businesses: BusinessBalance[];
  earned_paise: number;
  paid_paise: number;
  outstanding_paise: number;
  unconfirmed_payouts: number;
};

export type AdminOverview = {
  businesses: number;
  active_businesses: number;
  influencers: number;
  verified_influencers: number;
  active_campaigns: number;
  verified_bills: number;
  gmv_paise: number;
  double_revenue_month_paise: number;
  month: string;
  influencers_waiting: number;
  flagged_redemptions: number;
  new_leads: number;
  draft_invoices: number;
};

export type PublicInfluencer = {
  handle: string;
  display_name: string;
  avatar_url: string | null;
  platform: Platform;
  profile_url: string | null;
  niches: Niche[];
  follower_count: number;
  bio: string | null;
  home_city: string | null;
  verified: boolean;
  record: {
    campaigns_completed: number;
    verified_bills: number;
    areas_reached: string[];
    businesses_worked_with: number;
  };
};

export type Payout = {
  id: string;
  business_id: string;
  business_name: string;
  influencer_id: string;
  influencer_handle: string;
  influencer_name: string;
  period: string;
  amount_paise: number;
  reference: string;
  paid_at: string;
  recorded_by_name: string | null;
  influencer_confirmed_at: string | null;
  note: string | null;
  created_at: string;
};

export type InfluencerBalance = {
  influencer_id: string;
  handle: string;
  display_name: string;
  earned_paise: number;
  paid_paise: number;
  confirmed_paise: number;
  outstanding_paise: number;
};

export type StatementRow = {
  influencer_id: string;
  handle: string;
  display_name: string;
  verified_bills: number;
  sales_paise: number;
  commission_paise: number;
  paid_for_period_paise: number;
};

export type Statement = {
  business_id: string;
  business_name: string;
  period: string;
  rows: StatementRow[];
  verified_bills: number;
  sales_paise: number;
  commission_paise: number;
  paid_for_period_paise: number;
  payouts: Payout[];
  balances: InfluencerBalance[];
};

export type InvoiceStatus = "draft" | "issued" | "paid" | "void";

export type InvoiceLine = {
  campaign_id: string;
  campaign_title: string;
  verified_bills: number;
  fee_per_bill_paise: number;
  amount_paise: number;
  capped: boolean;
};

export type Invoice = {
  id: string;
  number: string;
  business_id: string;
  business_name: string;
  business_gstin: string | null;
  campaign_id: string | null;
  period: string | null;
  line_items: InvoiceLine[];
  subtotal_paise: number;
  tax_bps: number;
  tax_paise: number;
  total_paise: number;
  status: InvoiceStatus;
  issued_at: string | null;
  paid_at: string | null;
  voided_at: string | null;
  notes: string | null;
  tax_note: string;
  created_at: string;
};

export type InvoiceListItem = Pick<
  Invoice,
  "id" | "number" | "business_id" | "business_name" | "period" | "campaign_id" | "total_paise" | "status" | "issued_at" | "paid_at" | "created_at"
>;

export type PlatformSetting = {
  key: string;
  value: number;
  default: number;
  minimum: number;
  maximum: number;
  label: string;
  help: string;
};

export type AuditEntry = {
  id: string;
  created_at: string;
  actor_name: string | null;
  actor_email: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  data: Record<string, unknown>;
  ip: string | null;
};

export type LeadStatus = "new" | "contacted" | "closed";

export type Lead = {
  id: string;
  name: string;
  email: string;
  phone: string | null;
  business_name: string | null;
  city: string | null;
  message: string | null;
  status: LeadStatus;
  notes: string | null;
  created_at: string;
};
