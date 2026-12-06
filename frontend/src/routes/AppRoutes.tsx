import { lazy, Suspense, type ReactNode } from "react";
import { Route, Routes } from "react-router-dom";
import { DashboardLayout } from "../layouts/DashboardLayout";
import { LoadingState } from "../components/ui/StateViews";
import { NotFoundPage } from "../pages/ErrorPages";
import { AdminRoute, GuestRoute, PlatformRoute, ProtectedRoute } from "./guards";

// Pages are code-split so the charting library only loads when a chart page is opened.
const HomePage = lazy(() => import("../pages/HomePage"));
const LoginPage = lazy(() => import("../pages/auth/LoginPage"));
const RegisterPage = lazy(() => import("../pages/auth/RegisterPage"));
const CheckEmailPage = lazy(() => import("../pages/auth/CheckEmailPage"));
const CompanySignupPage = lazy(() => import("../pages/auth/CompanySignupPage"));
const VerifyEmailPage = lazy(() => import("../pages/auth/VerifyEmailPage"));
const ForgotPasswordPage = lazy(() => import("../pages/auth/ForgotPasswordPage"));
const ResetPasswordPage = lazy(() => import("../pages/auth/ResetPasswordPage"));
const MfaChallengePage = lazy(() => import("../pages/auth/MfaChallengePage"));
const SocialCompletePage = lazy(() => import("../pages/auth/SocialCompletePage"));
const DashboardPage = lazy(() => import("../pages/DashboardPage"));
const PredictPage = lazy(() => import("../pages/predictions/PredictPage"));
const PredictionHistoryPage = lazy(() => import("../pages/predictions/PredictionHistoryPage"));
const ActivityPage = lazy(() => import("../pages/ActivityPage"));
const AlertsPage = lazy(() => import("../pages/AlertsPage"));
const FilesPage = lazy(() => import("../pages/FilesPage"));
const SettingsPage = lazy(() => import("../pages/SettingsPage"));
const AdminOverviewPage = lazy(() => import("../pages/admin/AdminOverviewPage"));
const UsersPage = lazy(() => import("../pages/admin/UsersPage"));
const SecurityEventsPage = lazy(() => import("../pages/admin/SecurityEventsPage"));
const DetectionRulesPage = lazy(() => import("../pages/admin/DetectionRulesPage"));
const ModelsPage = lazy(() => import("../pages/admin/ModelsPage"));
const RiskReportsPage = lazy(() => import("../pages/admin/RiskReportsPage"));
const OrganizationPage = lazy(() => import("../pages/admin/OrganizationPage"));
const PlatformPage = lazy(() => import("../pages/admin/PlatformPage"));
const SharedFilesPage = lazy(() => import("../pages/SharedFilesPage"));
const PersonaRevealPage = lazy(() => import("../pages/predictions/PersonaRevealPage"));

const admin = (page: ReactNode) => <AdminRoute>{page}</AdminRoute>;

export function AppRoutes() {
  return (
    <Suspense fallback={<div className="flex min-h-screen items-center justify-center"><LoadingState /></div>}>
      <Routes>
        <Route path="/" element={<HomePage />} />
        <Route path="/login" element={<GuestRoute><LoginPage /></GuestRoute>} />
        <Route path="/admin-login" element={<GuestRoute><LoginPage variant="admin" /></GuestRoute>} />
        <Route path="/user-login" element={<GuestRoute><LoginPage variant="user" /></GuestRoute>} />
        <Route path="/register" element={<GuestRoute><RegisterPage /></GuestRoute>} />
        <Route path="/check-email" element={<GuestRoute><CheckEmailPage /></GuestRoute>} />
        <Route path="/register-company" element={<GuestRoute><CompanySignupPage /></GuestRoute>} />
        <Route path="/forgot-password" element={<GuestRoute><ForgotPasswordPage /></GuestRoute>} />
        <Route path="/login/2fa" element={<GuestRoute><MfaChallengePage /></GuestRoute>} />
        {/* Links opened from emails / OAuth redirects work whether or not someone is signed in. */}
        <Route path="/verify-email" element={<VerifyEmailPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/auth/complete" element={<SocialCompletePage />} />
        <Route element={<ProtectedRoute><DashboardLayout /></ProtectedRoute>}>
          <Route path="/dashboard" element={<DashboardPage />} />
          <Route path="/predict" element={<PredictPage />} />
          <Route path="/predictions" element={<PredictionHistoryPage />} />
          <Route path="/activity" element={<ActivityPage />} />
          <Route path="/alerts" element={<AlertsPage />} />
          <Route path="/files" element={<FilesPage />} />
          <Route path="/shared" element={<SharedFilesPage />} />
          <Route path="/persona" element={<PersonaRevealPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="/admin" element={admin(<AdminOverviewPage />)} />
          <Route path="/admin/users" element={admin(<UsersPage />)} />
          <Route path="/admin/security-events" element={admin(<SecurityEventsPage />)} />
          <Route path="/admin/rules" element={admin(<DetectionRulesPage />)} />
          <Route path="/admin/models" element={admin(<ModelsPage />)} />
          <Route path="/admin/risk" element={admin(<RiskReportsPage />)} />
          <Route path="/admin/organization" element={admin(<OrganizationPage />)} />
          <Route path="/platform" element={<PlatformRoute><PlatformPage /></PlatformRoute>} />
          <Route path="*" element={<NotFoundPage />} />
        </Route>
      </Routes>
    </Suspense>
  );
}
