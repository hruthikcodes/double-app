import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router";

import { ErrorBoundary } from "@/components/ErrorBoundary";
import { AppShell } from "@/components/layout/AppShell";
import { AppHome, RequireAuth, RequireRole } from "@/components/layout/RequireAuth";
import { PageSpinner } from "@/components/ui";

const HomePage = lazy(() => import("@/pages/marketing/HomePage"));
const PricingPage = lazy(() => import("@/pages/marketing/PricingPage"));
const HowItWorksPage = lazy(() => import("@/pages/marketing/HowItWorksPage"));
const ContactPage = lazy(() => import("@/pages/marketing/ContactPage"));
const DataDeletionPage = lazy(() => import("@/pages/marketing/DataDeletionPage"));
const NotFoundPage = lazy(() => import("@/pages/NotFoundPage"));
const LoginPage = lazy(() => import("@/pages/auth/LoginPage"));
const SignupPage = lazy(() => import("@/pages/auth/SignupPage"));
const ForgotPasswordPage = lazy(() => import("@/pages/auth/ForgotPasswordPage"));
const ResetPasswordPage = lazy(() => import("@/pages/auth/ResetPasswordPage"));
const ConfirmEmailPage = lazy(() => import("@/pages/auth/EmailLinkPages").then((m) => ({ default: m.ConfirmEmailPage })));
const UnsubscribePage = lazy(() => import("@/pages/auth/EmailLinkPages").then((m) => ({ default: m.UnsubscribePage })));
const DashboardPage = lazy(() => import("@/pages/app/DashboardPage"));
const AccountPage = lazy(() => import("@/pages/app/AccountPage"));
const NotificationsPage = lazy(() => import("@/pages/app/NotificationsPage"));
const PaymentPage = lazy(() => import("@/pages/payments/PaymentPage"));
const BusinessOnboardingPage = lazy(() => import("@/pages/business/BusinessOnboardingPage"));
const BusinessSettingsPage = lazy(() => import("@/pages/business/BusinessSettingsPage"));
const InfluencerOnboardingPage = lazy(() => import("@/pages/influencer/InfluencerOnboardingPage"));
const InfluencerProfilePage = lazy(() => import("@/pages/influencer/InfluencerProfilePage"));
const InstagramPage = lazy(() => import("@/pages/influencer/InstagramPage"));
const AdminOverviewPage = lazy(() => import("@/pages/admin/AdminOverviewPage"));
const AdminVerificationPage = lazy(() => import("@/pages/admin/AdminVerificationPage"));
const AdminInfluencerPage = lazy(() => import("@/pages/admin/AdminInfluencerPage"));
const AdminBusinessesPage = lazy(() => import("@/pages/admin/AdminBusinessesPage"));
const AdminBusinessPage = lazy(() => import("@/pages/admin/AdminBusinessPage"));
const AdminAccountsPage = lazy(() => import("@/pages/admin/AdminAccountsPage"));
const AdminAccountPage = lazy(() => import("@/pages/admin/AdminAccountPage"));
const AdminActivityPage = lazy(() => import("@/pages/admin/AdminActivityPage"));
const AdminInsightsPage = lazy(() => import("@/pages/admin/AdminInsightsPage"));
const AdminCodesPage = lazy(() => import("@/pages/admin/AdminCodesPage"));
const AdminBillsPage = lazy(() => import("@/pages/admin/AdminBillsPage"));
const AdminBookingsPage = lazy(() => import("@/pages/admin/AdminBookingsPage"));
const AdminMoneyPage = lazy(() => import("@/pages/admin/AdminMoneyPage"));
const AdminPlacesPage = lazy(() => import("@/pages/admin/AdminPlacesPage"));
const AdminSystemPage = lazy(() => import("@/pages/admin/AdminSystemPage"));
const CampaignsPage = lazy(() => import("@/pages/campaigns/CampaignsPage"));
const CampaignNewPage = lazy(() => import("@/pages/campaigns/CampaignNewPage"));
const CampaignEditPage = lazy(() => import("@/pages/campaigns/CampaignEditPage"));
const CampaignDetailPage = lazy(() => import("@/pages/campaigns/CampaignDetailPage"));
const FindInfluencersPage = lazy(() => import("@/pages/campaigns/FindInfluencersPage"));
const DealsPage = lazy(() => import("@/pages/deals/DealsPage"));
const DealDetailPage = lazy(() => import("@/pages/deals/DealDetailPage"));
const OfferPage = lazy(() => import("@/pages/offer/OfferPage"));
const RedeemPage = lazy(() => import("@/pages/redeem/RedeemPage"));
const AdminInvoicesPage = lazy(() => import("@/pages/admin/AdminInvoicesPage"));
const AdminLeadsPage = lazy(() => import("@/pages/admin/AdminLeadsPage"));
const AdminSettingsPage = lazy(() => import("@/pages/admin/AdminSettingsPage"));
const PaymentsPage = lazy(() => import("@/pages/settlements/PaymentsPage"));
const InvoicesPage = lazy(() => import("@/pages/invoices/InvoicesPage"));
const InvoiceDetailPage = lazy(() => import("@/pages/invoices/InvoiceDetailPage"));
const InvoicePrintPage = lazy(() => import("@/pages/invoices/InvoicePrintPage"));
const EarningsPage = lazy(() => import("@/pages/influencer/EarningsPage"));
const PublicProfilePage = lazy(() => import("@/pages/public/PublicProfilePage"));
const LaunchMarketingPage = lazy(() => import("@/pages/marketing/LaunchPage"));
const LaunchCampaignsPage = lazy(() => import("@/pages/launch/LaunchCampaignsPage"));
const LaunchPlannerPage = lazy(() => import("@/pages/launch/LaunchPlannerPage"));
const LaunchCampaignDetailPage = lazy(() => import("@/pages/launch/LaunchCampaignDetailPage"));
const LaunchFindPagesPage = lazy(() => import("@/pages/launch/LaunchFindPagesPage"));
const LaunchBookingPage = lazy(() => import("@/pages/launch/LaunchBookingPage"));
const OffersPage = lazy(() => import("@/pages/offers/OffersPage"));
const OfferDetailPage = lazy(() => import("@/pages/offers/OfferDetailPage"));
const AdminLaunchQueuePage = lazy(() => import("@/pages/admin/AdminLaunchQueuePage"));

/** Campaign screens, mounted under /app/campaigns (owners) and /admin/campaigns (NextBanyan team). */
function campaignRoutes(base: string) {
  return [
    <Route key="list" path={base} element={<CampaignsPage />} />,
    <Route key="new" path={`${base}/new`} element={<CampaignNewPage />} />,
    <Route key="detail" path={`${base}/:id`} element={<CampaignDetailPage />} />,
    <Route key="edit" path={`${base}/:id/edit`} element={<CampaignEditPage />} />,
    <Route key="find" path={`${base}/:id/find`} element={<FindInfluencersPage />} />,
  ];
}

/** Launch Campaign screens, under /app/launch (brands) and /admin/launch (NextBanyan team). */
function launchRoutes(base: string) {
  return [
    <Route key="l-list" path={base} element={<LaunchCampaignsPage />} />,
    <Route key="l-new" path={`${base}/new`} element={<LaunchPlannerPage />} />,
    <Route key="l-booking" path={`${base}/bookings/:id`} element={<LaunchBookingPage />} />,
    <Route key="l-detail" path={`${base}/:id`} element={<LaunchCampaignDetailPage />} />,
    <Route key="l-edit" path={`${base}/:id/edit`} element={<LaunchPlannerPage />} />,
    <Route key="l-find" path={`${base}/:id/lines/:lineId/find`} element={<LaunchFindPagesPage />} />,
  ];
}

export default function App() {
  return (
    <ErrorBoundary>
      <Suspense fallback={<PageSpinner />}>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/pricing" element={<PricingPage />} />
        <Route path="/how-it-works" element={<HowItWorksPage />} />
        <Route path="/contact" element={<ContactPage />} />
        <Route path="/launch" element={<LaunchMarketingPage />} />
        <Route path="/data-deletion" element={<DataDeletionPage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/confirm-email" element={<ConfirmEmailPage />} />
        <Route path="/unsubscribe" element={<UnsubscribePage />} />
        <Route path="/o/:slug" element={<OfferPage />} />
        <Route path="/i/:handle" element={<PublicProfilePage />} />

        <Route element={<RequireAuth />}>
          <Route path="/app" element={<AppHome />} />
          <Route element={<RequireRole roles={["business_owner"]} />}>
            <Route path="/app/onboarding/business" element={<BusinessOnboardingPage />} />
          </Route>
          <Route element={<RequireRole roles={["influencer"]} />}>
            <Route path="/app/onboarding/influencer" element={<InfluencerOnboardingPage />} />
          </Route>
          <Route element={<RequireRole roles={["business_owner", "admin"]} />}>
            <Route path="/invoices/:id/print" element={<InvoicePrintPage />} />
          </Route>

          <Route element={<AppShell />}>
            <Route path="/app/dashboard" element={<DashboardPage />} />
            <Route path="/app/account" element={<AccountPage />} />
            <Route path="/app/notifications" element={<NotificationsPage />} />
            <Route path="/payments/:id" element={<PaymentPage />} />
            <Route element={<RequireRole roles={["business_owner"]} />}>
              <Route path="/app/business" element={<BusinessSettingsPage />} />
              <Route path="/app/payments" element={<PaymentsPage />} />
              <Route path="/app/invoices" element={<InvoicesPage />} />
              <Route path="/app/invoices/:id" element={<InvoiceDetailPage />} />
              {campaignRoutes("/app/campaigns")}
              {launchRoutes("/app/launch")}
            </Route>
            <Route element={<RequireRole roles={["business_staff", "business_owner", "admin"]} />}>
              <Route path="/redeem" element={<RedeemPage />} />
            </Route>
            <Route element={<RequireRole roles={["business_owner", "influencer", "admin"]} />}>
              <Route path="/app/deals" element={<DealsPage />} />
              <Route path="/app/deals/:id" element={<DealDetailPage />} />
            </Route>
            <Route element={<RequireRole roles={["influencer"]} />}>
              <Route path="/app/profile" element={<InfluencerProfilePage />} />
              <Route path="/app/instagram" element={<InstagramPage />} />
              <Route path="/app/earnings" element={<EarningsPage />} />
              <Route path="/app/offers" element={<OffersPage />} />
              <Route path="/app/offers/:id" element={<OfferDetailPage />} />
            </Route>
            <Route element={<RequireRole roles={["admin"]} />}>
              <Route path="/admin" element={<AdminOverviewPage />} />
              <Route path="/admin/verification" element={<AdminVerificationPage />} />
              <Route path="/admin/verification/:id" element={<AdminInfluencerPage />} />
              <Route path="/admin/users" element={<AdminAccountsPage />} />
              <Route path="/admin/users/:id" element={<AdminAccountPage />} />
              <Route path="/admin/activity" element={<AdminActivityPage />} />
              <Route path="/admin/insights" element={<AdminInsightsPage />} />
              <Route path="/admin/businesses" element={<AdminBusinessesPage />} />
              <Route path="/admin/businesses/:id" element={<AdminBusinessPage />} />
              <Route path="/admin/codes" element={<AdminCodesPage />} />
              <Route path="/admin/bills" element={<AdminBillsPage />} />
              <Route path="/admin/money" element={<AdminMoneyPage />} />
              <Route path="/admin/invoices" element={<AdminInvoicesPage />} />
              <Route path="/admin/invoices/:id" element={<InvoiceDetailPage />} />
              <Route path="/admin/leads" element={<AdminLeadsPage />} />
              <Route path="/admin/places" element={<AdminPlacesPage />} />
              <Route path="/admin/system" element={<AdminSystemPage />} />
              <Route path="/admin/settings" element={<AdminSettingsPage />} />
              {campaignRoutes("/admin/campaigns")}
              <Route path="/admin/launch/bookings" element={<AdminBookingsPage />} />
              {launchRoutes("/admin/launch")}
              {/* Where these pages used to be: older notifications still link there. */}
              <Route path="/admin/flags" element={<Navigate to="/admin/bills?status=flagged" replace />} />
              <Route path="/admin/audit" element={<Navigate to="/admin/activity" replace />} />
              <Route path="/admin/launch-queue" element={<AdminLaunchQueuePage />} />
            </Route>
          </Route>
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Routes>
      </Suspense>
    </ErrorBoundary>
  );
}
