import { createContext, useContext, useEffect, useState, type ReactNode } from "react";
import { apiRequest, setAccessToken, type Organization, type SafeUser } from "../services/api";

type AuthContextValue = {
  user: SafeUser | null;
  loading: boolean;
  organizations: Organization[];
  activeOrganization: Organization | null;
  login: (email: string, password: string) => Promise<void>;
  register: (email: string, password: string, firstName: string, lastName: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshOrganizations: () => Promise<void>;
  switchOrganization: (organizationId: string) => Promise<void>;
};

const AuthContext = createContext<AuthContextValue | null>(null);
let refreshRestorePromise: Promise<{ access_token: string; user: SafeUser }> | null = null;

export function AuthProvider({
  children,
  initialUser = null,
  initialLoading = true,
}: {
  children: ReactNode;
  initialUser?: SafeUser | null;
  initialLoading?: boolean;
}) {
  const [user, setUser] = useState<SafeUser | null>(initialUser);
  const [loading, setLoading] = useState(initialLoading);
  const [organizations, setOrganizations] = useState<Organization[]>([]);
  const [activeOrganization, setActiveOrganization] = useState<Organization | null>(null);

  async function refreshOrganizations() {
    const result = await apiRequest<Organization[]>("/api/v1/organizations");
    setOrganizations(result);
    setActiveOrganization((current) => current ?? result[0] ?? null);
  }

  useEffect(() => {
    if (!initialLoading) return;
    let cancelled = false;
    refreshRestorePromise ??= apiRequest<{ access_token: string; user: SafeUser }>(
      "/api/v1/auth/refresh",
      { method: "POST" },
    );
    refreshRestorePromise
      .then(async (result) => {
        if (cancelled) return;
        setAccessToken(result.access_token);
        setUser(result.user);
        await refreshOrganizations();
      })
      .catch(() => {
        if (cancelled) return;
        setAccessToken(null);
        setUser(null);
      })
      .finally(() => {
        refreshRestorePromise = null;
        if (!cancelled) setLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function login(email: string, password: string) {
    const result = await apiRequest<{ access_token: string; user: SafeUser }>(
      "/api/v1/auth/login",
      { method: "POST", body: JSON.stringify({ email, password }) },
    );
    setAccessToken(result.access_token);
    setUser(result.user);
    await refreshOrganizations();
  }

  async function register(email: string, password: string, firstName: string, lastName: string) {
    await apiRequest("/api/v1/auth/register", {
      method: "POST",
      body: JSON.stringify({
        email,
        password,
        first_name: firstName,
        last_name: lastName,
      }),
    });
  }

  async function logout() {
    await apiRequest("/api/v1/auth/logout", { method: "POST", body: "{}" });
    setAccessToken(null);
    setUser(null);
    setOrganizations([]);
    setActiveOrganization(null);
  }

  async function switchOrganization(organizationId: string) {
    const result = await apiRequest<Organization>(
      `/api/v1/organizations/${organizationId}/switch`,
      { method: "POST", body: "{}" },
    );
    setActiveOrganization(result);
  }

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        organizations,
        activeOrganization,
        login,
        register,
        logout,
        refreshOrganizations,
        switchOrganization,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used within AuthProvider");
  return context;
}
