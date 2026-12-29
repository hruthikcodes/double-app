/** API types mirroring backend/app/schemas. Money is integer paise; percentages are basis points. */

export type Role = "admin" | "business_owner" | "business_staff" | "influencer";
export const ROLE_LABEL: Record<Role, string> = {
  admin: "NextBanyan admin",
  business_owner: "Business owner",
  business_staff: "Counter staff",
  influencer: "Creator",
};
export type BusinessCategory =
  | "cafe"
  | "restaurant"
  | "bakery"
  | "salon"
  | "gym"
  | "retail"
  | "film"
  | "agency"
  | "automobile"
  | "beauty"
  | "fashion"
  | "events"
  | "app"
  | "other";
export type BusinessStatus = "active" | "suspended";
export type PricingPlan = "per_bill" | "subscription";
export type Platform = "instagram" | "youtube" | "other";
export type Niche =
  | "food"
  | "lifestyle"
  | "fitness"
  | "fashion"
  | "tech"
  | "family"
  | "movies"
  | "comedy"
  | "auto"
  | "beauty"
  | "news"
  | "education"
  | "other";
export type AccountType =
  | "influencer"
  | "meme_page"
  | "movie_page"
  | "city_page"
  | "auto_page"
  | "college_page"
  | "fashion_page"
  | "news_page"
  | "designer";
export type Language =
  | "telugu"
  | "hindi"
  | "english"
  | "tamil"
  | "kannada"
  | "malayalam"
  | "marathi"
  | "bengali"
  | "gujarati"
  | "punjabi"
  | "urdu";
export type ContentRating = "family" | "general" | "mature";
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
  { value: "movies", label: "Movies" },
  { value: "comedy", label: "Comedy" },
  { value: "auto", label: "Cars & bikes" },
  { value: "beauty", label: "Beauty" },
  { value: "news", label: "News" },
  { value: "education", label: "Campus life" },
  { value: "other", label: "Other" },
];
/** Local businesses use branches and one-time codes; brands and agencies run Launch Campaigns. */
export const CATEGORIES: { value: BusinessCategory; label: string; group: "local" | "brand" }[] = [
  { value: "cafe", label: "Café", group: "local" },
  { value: "restaurant", label: "Restaurant", group: "local" },
  { value: "bakery", label: "Bakery", group: "local" },
  { value: "salon", label: "Salon", group: "local" },
  { value: "gym", label: "Gym", group: "local" },
  { value: "retail", label: "Retail shop", group: "local" },
  { value: "film", label: "Film production or distribution", group: "brand" },
  { value: "agency", label: "PR or marketing agency", group: "brand" },
  { value: "automobile", label: "Automobile brand or dealer", group: "brand" },
  { value: "beauty", label: "Cosmetics and beauty brand", group: "brand" },
  { value: "fashion", label: "Fashion brand", group: "brand" },
  { value: "events", label: "Events and ticketing", group: "brand" },
  { value: "app", label: "Mobile app or startup", group: "brand" },
  { value: "other", label: "Other", group: "local" },
];
export const BRAND_CATEGORIES: BusinessCategory[] = CATEGORIES.filter((c) => c.group === "brand").map((c) => c.value);
export const isBrandCategory = (c: BusinessCategory | null | undefined): boolean => !!c && BRAND_CATEGORIES.includes(c);

export const ACCOUNT_TYPES: { value: AccountType; label: string; promotes: string }[] = [
  { value: "influencer", label: "Influencer", promotes: "Personal endorsements" },
  { value: "meme_page", label: "Meme page", promotes: "Humorous product promotions" },
  { value: "movie_page", label: "Movie or fan page", promotes: "Trailers and movie releases" },
  { value: "city_page", label: "City page", promotes: "Local businesses and events" },
  { value: "auto_page", label: "Automobile page", promotes: "New vehicle launches" },
  { value: "college_page", label: "College page", promotes: "Youth-focused campaigns" },
  { value: "fashion_page", label: "Fashion and beauty page", promotes: "Cosmetics and clothing" },
  { value: "news_page", label: "News and entertainment page", promotes: "Sponsored announcements" },
  { value: "designer", label: "Meme designer", promotes: "Original memes for pages to post" },
];
/** Accounts with an audience; designers make what those pages post. */
export const PAGE_TYPES = ACCOUNT_TYPES.filter((a) => a.value !== "designer");
export const accountTypeLabel = (t: AccountType): string => ACCOUNT_TYPES.find((a) => a.value === t)?.label ?? t;
export const LANGUAGES: { value: Language; label: string }[] = [
  { value: "telugu", label: "Telugu" },
  { value: "hindi", label: "Hindi" },
  { value: "english", label: "English" },
  { value: "tamil", label: "Tamil" },
  { value: "kannada", label: "Kannada" },
  { value: "malayalam", label: "Malayalam" },
  { value: "marathi", label: "Marathi" },
  { value: "bengali", label: "Bengali" },
  { value: "gujarati", label: "Gujarati" },
  { value: "punjabi", label: "Punjabi" },
  { value: "urdu", label: "Urdu" },
];
export const CONTENT_RATINGS: { value: ContentRating; label: string; hint: string }[] = [
  { value: "family", label: "Family-friendly", hint: "Safe for all ages" },
  { value: "general", label: "General", hint: "Everyday humour, mild language" },
  { value: "mature", label: "Mature", hint: "Adult humour or strong language" },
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

/** Where someone's notifications go besides the app. */
export type Updates = {
  email_available: boolean;
  email_confirmed: boolean;
  email_on: boolean;
  whatsapp_available: boolean;
  whatsapp_number: string | null;
  whatsapp_on: boolean;
};

export type Me = {
  user: User;
  business: { id: string; name: string; category: BusinessCategory; status: BusinessStatus; branch_count: number } | null;
  influencer: {
    id: string;
    handle: string;
    display_name: string;
    account_type: AccountType;
    verification_status: VerificationStatus;
    submitted_at: string | null;
    has_audience: boolean;
  } | null;
  staff_branches: { id: string; name: string; business_id: string; business_name: string; locality_name: string }[];
  unread_notifications: number;
  updates: Updates;
  /** Set while an admin has this account open. */
  opened_by: { name: string; until: string } | null;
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
  account_type: AccountType;
  languages: Language[];
  content_rating: ContentRating;
  median_reach: number | null;
  avg_shares: number | null;
  rate_post_paise: number | null;
  rate_story_paise: number | null;
  rate_reel_paise: number | null;
  payout_upi: string | null;
  ownership_code: string | null;
  ownership_verified_at: string | null;
  verification_status: VerificationStatus;
  verification_note: string | null;
  has_insights: boolean;
  submitted_at: string | null;
  verified_at: string | null;
  created_at: string;
  audience: Audience;
  portfolio: { id: string; created_at: string }[];
  instagram: InstagramConnection;
};

/** The page's Instagram account, connected by its owner logging in there. */
export type InstagramConnection = {
  available: boolean;
  username: string | null;
  synced_at: string | null;
  needs_login: boolean;
};

/** `review_key` stands for what the team is looking at; an approval sends it back. */
export type AdminInfluencer = InfluencerProfile & { user_email: string; user_full_name: string; review_key: string };
export type AdminInfluencerListItem = {
  id: string;
  display_name: string;
  handle: string;
  platform: Platform;
  account_type: AccountType;
  ownership_verified: boolean;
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
  refunds_due: number;
  problems: string[];
  draft_invoices: number;
  active_launch_campaigns: number;
  launch_actions: number;
};

export type PublicInfluencer = {
  id: string;
  portfolio: string[];
  handle: string;
  display_name: string;
  avatar_url: string | null;
  platform: Platform;
  account_type: AccountType;
  languages: Language[];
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
    launch_posts_delivered: number;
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

/** What a Launch Campaign invoice charges for; `quantity` and `unit_paise` are null for the fee. */
export type LaunchInvoiceLine = {
  kind: "work" | "bonus" | "fee";
  description: string;
  quantity: number | null;
  unit_paise: number | null;
  amount_paise: number;
};

export type Invoice = {
  id: string;
  number: string;
  kind: "fees" | "launch";
  business_id: string;
  business_name: string;
  business_gstin: string | null;
  campaign_id: string | null;
  launch_campaign_id: string | null;
  launch_campaign_title: string | null;
  period: string | null;
  line_items: InvoiceLine[];
  launch_lines: LaunchInvoiceLine[];
  amount_due_paise: number;
  can_pay_online: boolean;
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
  | "id"
  | "number"
  | "business_id"
  | "business_name"
  | "period"
  | "campaign_id"
  | "launch_campaign_id"
  | "launch_campaign_title"
  | "total_paise"
  | "status"
  | "issued_at"
  | "paid_at"
  | "created_at"
>;

/** An outside service the platform can use. */
export type Connection = {
  key: "email" | "whatsapp" | "razorpay" | "instagram";
  is_on: boolean;
  is_test: boolean;
  problem: string | null;
};

/** A payment page opened at Razorpay. */
export type OnlinePayment = {
  id: string;
  status: "open" | "paid" | "cancelled" | "expired";
  amount_paise: number;
  is_test: boolean;
  invoice_id: string | null;
  launch_campaign_id: string | null;
  page_url: string | null;
  is_refund_due: boolean;
  refunded_at: string | null;
};

export type PlatformSetting = {
  key: string;
  value: number;
  default: number;
  minimum: number;
  maximum: number;
  label: string;
  help: string;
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

// ---- Launch Campaigns (backend/app/schemas/launch.py) ------------------------------------------

export type LaunchIndustry = "movie" | "automobile" | "cosmetics" | "restaurant" | "fashion" | "event" | "app" | "other";
export type LaunchObjective = "awareness" | "traffic" | "conversions";
export type BonusMetric = "none" | "link_clicks" | "conversions";
export type LaunchStatus = "draft" | "active" | "completed" | "cancelled";
export type BookingStatus =
  | "offered"
  | "declined"
  | "expired"
  | "withdrawn"
  | "accepted"
  | "submitted"
  | "changes_requested"
  | "approved"
  | "published"
  | "verified"
  | "completed"
  | "cancelled";
export type BonusStatus = "pending" | "earned" | "missed" | "held";
export type PayoutKind = "base" | "bonus";
export type LedgerKind = "funding" | "refund";
export type SubmissionStatus = "pending" | "approved" | "changes_requested";
export type Side = "page" | "brand" | "double";

export type IndustryTemplate = {
  industry: LaunchIndustry;
  label: string;
  creative_idea: string;
  measurement: string;
  result_label: string;
  objective: LaunchObjective;
  bonus_metric: BonusMetric;
  bonus_threshold: number;
  bonus_window_hours: number;
  example_title: string;
  example_brief: string;
  deliverables: string;
  guidelines: string[];
  note: string | null;
  mix: { account_type: AccountType; label: string; share_bps: number; base_paise: number; bonus_paise: number }[];
};
export type WaveTemplate = {
  key: string;
  label: string;
  steps: { day_offset: number; name: string; brief: string; weight: number }[];
};
export type LaunchTemplates = {
  fee_bps: number;
  offer_expiry_hours: number;
  disclosure_rule: string;
  payment_terms: string;
  industries: IndustryTemplate[];
  wave_templates: WaveTemplate[];
  account_types: { value: AccountType; label: string; promotes: string; default_base_paise: number; is_design: boolean }[];
};

export type Plan = {
  pages: number;
  designs: number;
  design_paise: number;
  base_paise: number;
  bonus_paise: number;
  creator_paise: number;
  fee_paise: number;
  total_paise: number;
};
export type Spend = {
  committed_creator_paise: number;
  earned_creator_paise: number;
  earned_fee_paise: number;
  earned_total_paise: number;
  paid_out_paise: number;
  funded_paise: number;
  refunded_paise: number;
  tax_paise: number;
  invoiced_paise: number;
  uninvoiced_paise: number;
  balance_paise: number;
};
export type LaunchWave = {
  id: string;
  position: number;
  name: string;
  brief: string | null;
  publish_from: string;
  publish_until: string;
};
export type LaunchLine = {
  id: string;
  wave_id: string;
  account_type: AccountType;
  label: string;
  pages_needed: number;
  base_paise: number;
  bonus_paise: number;
  offered: number;
  committed: number;
  delivered: number;
  open_slots: number;
};
export type BookingCounts = {
  offered: number;
  in_progress: number;
  delivered: number;
  declined: number;
  expired: number;
  withdrawn: number;
  cancelled: number;
};
export type LaunchCampaign = {
  id: string;
  business_id: string;
  business_name: string;
  is_managed: boolean;
  title: string;
  industry: LaunchIndustry;
  objective: LaunchObjective;
  brief: string;
  deliverables: string;
  dos_and_donts: string | null;
  destination_url: string | null;
  target_cities: City[];
  target_states: string[];
  target_age_brackets: AgeBracket[];
  languages: Language[];
  max_content_rating: ContentRating;
  launch_date: string | null;
  budget_paise: number;
  fee_bps: number;
  offer_expiry_hours: number;
  bonus_metric: BonusMetric;
  bonus_threshold: number | null;
  bonus_window_hours: number;
  result_label: string | null;
  bonus_condition: string | null;
  guidelines: string[];
  status: LaunchStatus;
  declarations_accepted_at: string | null;
  launched_at: string | null;
  completed_at: string | null;
  cancelled_at: string | null;
  starts_at: string;
  ends_at: string;
  created_at: string;
  updated_at: string;
  waves: LaunchWave[];
  lines: LaunchLine[];
  plan: Plan;
  tax_bps: number;
  spend: Spend;
  payable_online_paise: number;
  counts: BookingCounts;
};
export type LaunchCampaignListItem = {
  id: string;
  title: string;
  business_id: string;
  business_name: string;
  industry: LaunchIndustry;
  status: LaunchStatus;
  is_managed: boolean;
  budget_paise: number;
  plan_total_paise: number;
  pages_needed: number;
  pages_committed: number;
  starts_at: string;
  ends_at: string;
  created_at: string;
};
export type RecommendedLine = {
  wave: number;
  account_type: AccountType;
  label: string;
  pages_needed: number;
  base_paise: number;
  bonus_paise: number;
  available_pages: number;
  price_source: "rates" | "default";
};
export type Recommendation = { fee_bps: number; lines: RecommendedLine[]; plan: Plan; notes: string[] };

export type LaunchMatch = {
  influencer_id: string;
  handle: string;
  display_name: string;
  account_type: AccountType;
  follower_count: number;
  avatar_url: string | null;
  languages: Language[];
  content_rating: ContentRating;
  median_reach: number | null;
  reach_verified: boolean;
  rate_post_paise: number | null;
  launches_delivered: number;
  score: number;
  breakdown: { geo: number; age: number; reach: number; engagement: number; track_record: number; price: number; portfolio: number };
  portfolio: string[];
  reasons: string[];
  explanation: string;
  booking_id: string | null;
  booking_status: BookingStatus | null;
};
export type InviteResult = {
  invited: number;
  skipped: { influencer_id: string; handle: string | null; reason: string }[];
  open_slots: number;
};

export type PageBrief = {
  id: string;
  handle: string;
  display_name: string;
  account_type: AccountType;
  follower_count: number;
  avatar_url: string | null;
  profile_url: string | null;
};
export type Booking = {
  id: string;
  is_design: boolean;
  status: BookingStatus;
  source: string;
  match_score: number | null;
  base_paise: number;
  bonus_paise: number;
  max_earnings_paise: number;
  campaign: {
    id: string;
    title: string;
    business_name: string;
    industry: LaunchIndustry;
    brief: string;
    deliverables: string;
    dos_and_donts: string | null;
    guidelines: string[];
    bonus_metric: BonusMetric;
    bonus_condition: string | null;
    bonus_window_hours: number;
    launch_date: string | null;
    status: LaunchStatus;
    is_managed: boolean;
  };
  wave: { id: string; name: string; brief: string | null; publish_from: string; publish_until: string };
  line_id: string;
  account_type: AccountType;
  page: PageBrief;
  offered_at: string;
  offer_expires_at: string;
  design_due_at: string | null;
  responded_at: string | null;
  decline_reason: string | null;
  tracking_url: string | null;
  post_url: string | null;
  published_at: string | null;
  delivery_verified_at: string | null;
  payout_due_at: string | null;
  bonus_due_at: string | null;
  metrics: {
    views: number | null;
    reach: number | null;
    shares: number | null;
    likes: number | null;
    submitted_at: string | null;
    confirmed_at: string | null;
    from_instagram: boolean;
    has_screenshot: boolean;
  };
  conversions: number | null;
  valid_clicks: number;
  bonus_status: BonusStatus | null;
  bonus_decided_at: string | null;
  flag_reasons: string[];
  cancel_reason: string | null;
  completed_at: string | null;
  dispute: { raised_at: string; reason: string; raised_by: Side; resolved_at: string | null; resolution: string | null } | null;
  base_paid_paise: number;
  bonus_paid_paise: number;
  payment_terms: string;
  awaiting: Side | null;
  next_step: string | null;
  updated_at: string;
};
export type Submission = {
  id: string;
  version: number;
  caption: string;
  media_count: number;
  media_link: string | null;
  designer_handle: string | null;
  status: SubmissionStatus;
  feedback: string | null;
  reviewed_at: string | null;
  created_at: string;
};
export type LaunchPayout = {
  id: string;
  booking_id: string;
  kind: PayoutKind;
  amount_paise: number;
  reference: string;
  paid_at: string;
  confirmed_at: string | null;
  note: string | null;
};
export type BookingDetail = Booking & {
  submissions: Submission[];
  designs: { submission_id: string; designer_handle: string; caption: string; media_count: number }[];
  payouts: LaunchPayout[];
  timeline: { at: string; action: string; actor: string | null; note: string | null }[];
};
export type LedgerEntry = {
  id: string;
  kind: LedgerKind;
  amount_paise: number;
  reference: string;
  received_at: string;
  note: string | null;
  created_at: string;
};
export type PageGroup = { id: string; business_id: string; name: string; pages: PageBrief[]; created_at: string };

export type PageResult = {
  booking_id: string;
  page: PageBrief;
  wave_name: string;
  status: BookingStatus;
  published_at: string | null;
  post_url: string | null;
  base_paise: number;
  bonus_paise: number;
  earned_paise: number;
  cost_paise: number;
  views: number | null;
  reach: number | null;
  shares: number | null;
  valid_clicks: number;
  conversions: number | null;
  results: number;
  cost_per_result_paise: number | null;
  bonus_status: BonusStatus | null;
};
export type DesignResult = {
  booking_id: string;
  page: PageBrief;
  wave_name: string;
  status: BookingStatus;
  base_paise: number;
  cost_paise: number;
  used_by: number;
};
export type LaunchReport = {
  campaign_id: string;
  title: string;
  status: LaunchStatus;
  result_label: string;
  pages_booked: number;
  posts_published: number;
  posts_pending: number;
  pages_reporting: number;
  views: number;
  reach: number;
  shares: number;
  valid_clicks: number;
  conversions: number;
  results: number;
  plan: Plan;
  spend: Spend;
  remaining_budget_paise: number;
  cost_per_result_paise: number | null;
  cost_per_thousand_views_paise: number | null;
  best_pages: PageResult[];
  pages: PageResult[];
  designs: DesignResult[];
  waves: {
    wave_id: string;
    name: string;
    publish_from: string;
    publish_until: string;
    pages_booked: number;
    posts_published: number;
    views: number;
    valid_clicks: number;
    conversions: number;
  }[];
  daily: { date: string; valid_clicks: number }[];
  overlap_note: string;
};
export type QueueItem = {
  booking_id: string;
  campaign_id: string;
  campaign_title: string;
  business_name: string;
  handle: string;
  wave_name: string;
  status: BookingStatus;
  is_design: boolean;
  due_at: string | null;
  amount_paise: number | null;
  kind: string | null;
  note: string | null;
};
export type LaunchQueue = {
  drafts_to_review: QueueItem[];
  posts_to_verify: QueueItem[];
  metrics_to_confirm: QueueItem[];
  bonuses_to_decide: QueueItem[];
  payouts_due: QueueItem[];
  disputes: QueueItem[];
  funding: {
    campaign_id: string;
    title: string;
    business_name: string;
    status: LaunchStatus;
    plan_total_paise: number;
    owed_paise: number;
    funded_paise: number;
  }[];
  invoices_due: { campaign_id: string; title: string; business_name: string; amount_paise: number }[];
};
export type LaunchEarnings = {
  earned_paise: number;
  paid_paise: number;
  owed_paise: number;
  upcoming_paise: number;
  delivered_posts: number;
  rows: {
    booking_id: string;
    is_design: boolean;
    campaign_title: string;
    business_name: string;
    wave_name: string;
    status: BookingStatus;
    base_paise: number;
    bonus_paise: number;
    bonus_status: BonusStatus | null;
    earned_paise: number;
    paid_paise: number;
    upcoming_paise: number;
    due_at: string | null;
  }[];
};

// ---- For the NextBanyan team -------------------------------------------------------------------

export type AccountListItem = User & {
  /** Their business, @handle or the business they work for. */
  belongs_to: string | null;
};
export type Account = AccountListItem & {
  is_you: boolean;
  email_confirmed: boolean;
  email_updates: boolean;
  whatsapp_updates: boolean;
  login_paused_until: string | null;
  devices: { name: string; since: string; last_used_at: string }[];
  business: { id: string; name: string; status: BusinessStatus } | null;
  creator: { id: string; handle: string; verification_status: VerificationStatus } | null;
  branches: { id: string; name: string; business_id: string; business_name: string }[];
};

export type ActivityArea =
  | "accounts"
  | "businesses"
  | "creators"
  | "local"
  | "bills"
  | "launch"
  | "money"
  | "enquiries"
  | "platform";
/** `who` and `text` make a sentence: "Raj" + "accepted the deal of @foodieraj in Dinner". */
export type ActivityEntry = {
  id: string;
  created_at: string;
  who: string;
  for_name: string | null;
  actor_id: string | null;
  by_team: boolean;
  text: string;
  link: string | null;
  area: ActivityArea;
  details: { label: string; value: string; old: string | null }[];
  ip: string | null;
};

export type OfferCode = {
  id: string;
  code: string;
  status: CodeStatus;
  issued_at: string;
  expires_at: string;
  redeemed_at: string | null;
  deal_id: string;
  campaign_id: string;
  campaign_title: string;
  business_name: string;
  influencer_handle: string;
  bill_amount_paise: number | null;
  bill_status: RedemptionStatus | null;
};

/** What was paid: `received` and `invoice` came to us, `returned` and `page` went out, and
 * `creator` is what businesses paid creators themselves. */
export type MoneyKind = "received" | "returned" | "invoice" | "page" | "creator";
export type MoneyMovement = {
  id: string;
  kind: MoneyKind;
  at: string;
  amount_paise: number;
  business_id: string;
  business_name: string;
  handle: string | null;
  about: string;
  reference: string | null;
  confirmed_at: string | null;
  link: string;
};
export type MoneyPage = Page<MoneyMovement> & { totals: Record<MoneyKind, number> };
export type OwedRow = {
  business_id: string;
  business_name: string;
  commission_paise: number;
  invoices_paise: number;
  unbilled_fees_paise: number;
};
export type OnlinePaymentRow = {
  id: string;
  created_at: string;
  status: OnlinePayment["status"];
  amount_paise: number;
  is_test: boolean;
  paid_by: string;
  about: string;
  link: string | null;
  payment_id: string | null;
  method: string | null;
  paid_at: string | null;
  problem: string | null;
  refunded_at: string | null;
  refund_reference: string | null;
};
export type CreatorEarnings = { local: InfluencerReport; launch: LaunchEarnings };

export type Figure = {
  key: string;
  label: string;
  group: "people" | "local" | "launch";
  unit: "count" | "money";
  now: number;
  before: number;
  series: number[];
};
export type TopRow = { id: string; name: string; count: number; paise: number | null };
export type FeatureUse = {
  key: string;
  label: string;
  now: number;
  before: number;
  people: number;
  last_used_at: string | null;
};
export type Insights = {
  start: string;
  end: string;
  days: number;
  bucket: "day" | "week" | "month";
  buckets: string[];
  figures: Figure[];
  top_businesses: TopRow[];
  top_creators: TopRow[];
  top_pages: TopRow[];
  features: FeatureUse[];
};
export type SystemHealth = {
  problems: string[];
  running_since: string;
  job: { started_at: string | null; finished_at: string | null; error: string | null; result: Record<string, number> };
  backup: { last_at: string | null; size_bytes: number | null; kept: number } | null;
  disk_free_bytes: number;
  disk_total_bytes: number;
  memory_free_bytes: number | null;
  memory_total_bytes: number | null;
  database_bytes: number;
  uploads: number;
};

export type CityUse = City & { areas: number; branches: number; creators: number };
export type AreaUse = { id: string; name: string; branches: number };
