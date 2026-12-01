import { Navigate, Route, Routes } from "react-router-dom";
import { AppShell } from "../layouts/AppShell";
import { DashboardPage } from "../pages/DashboardPage";
import { PlaceholderPage } from "../pages/PlaceholderPage";
import { NotFoundPage } from "../pages/NotFoundPage";
import { LoginPage } from "../pages/LoginPage";
import { RegisterPage } from "../pages/RegisterPage";
import { ForgotPasswordPage } from "../pages/ForgotPasswordPage";
import { OrganizationsPage } from "../pages/OrganizationsPage";
import { useAuth } from "../auth/AuthContext";
import { LoadingState } from "../components/common/LoadingState";

function ProtectedAppShell() {
  const { user, loading } = useAuth();
  if (loading) return <LoadingState />;
  if (!user) return <Navigate to="/login" replace />;
  return <AppShell />;
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />
      <Route element={<ProtectedAppShell />}>
        <Route index element={<Navigate to="/overview" replace />} />
        <Route path="/overview" element={<DashboardPage />} />
        <Route path="/whatsapp-accounts" element={<PlaceholderPage />} />
        <Route path="/conversations" element={<PlaceholderPage />} />
        <Route path="/contacts" element={<PlaceholderPage />} />
        <Route path="/mcp-connections" element={<PlaceholderPage />} />
        <Route path="/permissions" element={<PlaceholderPage />} />
        <Route path="/automations" element={<PlaceholderPage />} />
        <Route path="/usage-billing" element={<PlaceholderPage />} />
        <Route path="/settings" element={<OrganizationsPage />} />
        <Route path="*" element={<NotFoundPage />} />
      </Route>
    </Routes>
  );
}
