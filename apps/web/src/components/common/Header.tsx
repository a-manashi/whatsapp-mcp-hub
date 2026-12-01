import { useAuth } from "../../auth/AuthContext";

export function Header() {
  const { user, organizations, activeOrganization, switchOrganization, logout } = useAuth();
  const displayName = user ? `${user.first_name} ${user.last_name}` : "User";
  return (
    <header className="app-header">
      <select
        className="breadcrumb"
        aria-label="Organization selector"
        value={activeOrganization?.id ?? ""}
        onChange={(event) => void switchOrganization(event.target.value)}
      >
        <option value="" disabled>{organizations[0]?.name ?? "Select organization"}</option>
        {organizations.map((organization) => (
          <option key={organization.id} value={organization.id}>{organization.name}</option>
        ))}
      </select>
      <div className="header-user" aria-label="Authenticated user">
        <span className="status-dot" aria-hidden="true" />{displayName}
        <button type="button" onClick={() => void logout()}>Logout</button>
      </div>
    </header>
  );
}
