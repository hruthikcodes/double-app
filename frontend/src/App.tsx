import { lazy, Suspense } from "react";
import { Navigate, Route, Routes } from "react-router";

import { AppShell } from "@/components/layout/AppShell";
import { AppHome, RequireAuth, RequireRole } from "@/components/layout/RequireAuth";
import { PageSpinner } from "@/components/ui";

const HomePage = lazy(() => import("@/pages/HomePage"));
const NotFoundPage = lazy(() => import("@/pages/NotFoundPage"));
const LoginPage = lazy(() => import("@/pages/auth/LoginPage"));
const SignupPage = lazy(() => import("@/pages/auth/SignupPage"));
const ForgotPasswordPage = lazy(() => import("@/pages/auth/ForgotPasswordPage"));
const ResetPasswordPage = lazy(() => import("@/pages/auth/ResetPasswordPage"));
const DashboardPage = lazy(() => import("@/pages/app/DashboardPage"));
const AccountPage = lazy(() => import("@/pages/app/AccountPage"));
const NotificationsPage = lazy(() => import("@/pages/app/NotificationsPage"));
const BusinessOnboardingPage = lazy(() => import("@/pages/business/BusinessOnboardingPage"));
const BusinessSettingsPage = lazy(() => import("@/pages/business/BusinessSettingsPage"));
const InfluencerOnboardingPage = lazy(() => import("@/pages/influencer/InfluencerOnboardingPage"));
const InfluencerProfilePage = lazy(() => import("@/pages/influencer/InfluencerProfilePage"));
const AdminOverviewPage = lazy(() => import("@/pages/admin/AdminOverviewPage"));
const AdminVerificationPage = lazy(() => import("@/pages/admin/AdminVerificationPage"));
const AdminInfluencerPage = lazy(() => import("@/pages/admin/AdminInfluencerPage"));
const AdminBusinessesPage = lazy(() => import("@/pages/admin/AdminBusinessesPage"));

export default function App() {
  return (
    <Suspense fallback={<PageSpinner />}>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/login" element={<LoginPage />} />
        <Route path="/signup" element={<SignupPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />

        <Route element={<RequireAuth />}>
          <Route path="/app" element={<AppHome />} />
          <Route element={<RequireRole roles={["business_owner"]} />}>
            <Route path="/app/onboarding/business" element={<BusinessOnboardingPage />} />
          </Route>
          <Route element={<RequireRole roles={["influencer"]} />}>
            <Route path="/app/onboarding/influencer" element={<InfluencerOnboardingPage />} />
          </Route>

          <Route element={<AppShell />}>
            <Route path="/app/dashboard" element={<DashboardPage />} />
            <Route path="/app/account" element={<AccountPage />} />
            <Route path="/app/notifications" element={<NotificationsPage />} />
            <Route element={<RequireRole roles={["business_owner"]} />}>
              <Route path="/app/business" element={<BusinessSettingsPage />} />
            </Route>
            <Route element={<RequireRole roles={["influencer"]} />}>
              <Route path="/app/profile" element={<InfluencerProfilePage />} />
            </Route>
            <Route element={<RequireRole roles={["admin"]} />}>
              <Route path="/admin" element={<AdminOverviewPage />} />
              <Route path="/admin/verification" element={<AdminVerificationPage />} />
              <Route path="/admin/verification/:id" element={<AdminInfluencerPage />} />
              <Route path="/admin/businesses" element={<AdminBusinessesPage />} />
            </Route>
          </Route>
          <Route path="/redeem" element={<Navigate to="/app/dashboard" replace />} />
        </Route>

        <Route path="*" element={<NotFoundPage />} />
      </Routes>
    </Suspense>
  );
}
