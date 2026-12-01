import { useEffect, useState, type FormEvent } from "react";
import { useAuth } from "../auth/AuthContext";
import { apiRequest, type Organization } from "../services/api";

export function OrganizationsPage() {
  const { organizations, activeOrganization, refreshOrganizations, switchOrganization } = useAuth();
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [error, setError] = useState("");
  const [members, setMembers] = useState<Array<{id:string; email:string; role:string; status:string}>>([]);
  const [memberEmail, setMemberEmail] = useState("");
  const [memberRole, setMemberRole] = useState("MEMBER");

  useEffect(() => {
    void refreshOrganizations();
  }, []);

  useEffect(() => {
    if (!activeOrganization) return;
    apiRequest<Array<{id:string; email:string; role:string; status:string}>>(
      `/api/v1/organizations/${activeOrganization.id}/members`,
    ).then(setMembers).catch(() => setMembers([]));
  }, [activeOrganization?.id]);

  async function createOrganization(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      await apiRequest<Organization>("/api/v1/organizations", {
        method: "POST",
        body: JSON.stringify({ name, slug: slug || null }),
      });
      setName("");
      setSlug("");
      await refreshOrganizations();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Organization creation failed");
    }
  }

  async function addMember(event: FormEvent) {
    event.preventDefault();
    if (!activeOrganization) return;
    setError("");
    try {
      await apiRequest(`/api/v1/organizations/${activeOrganization.id}/members`, {
        method: "POST",
        body: JSON.stringify({ email: memberEmail, role: memberRole }),
      });
      setMemberEmail("");
      const result = await apiRequest<Array<{id:string; email:string; role:string; status:string}>>(
        `/api/v1/organizations/${activeOrganization.id}/members`,
      );
      setMembers(result);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Member update failed");
    }
  }

  async function updateMember(memberId: string, role: string) {
    if (!activeOrganization) return;
    await apiRequest(`/api/v1/organizations/${activeOrganization.id}/members/${memberId}`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    });
  }

  async function removeMember(memberId: string) {
    if (!activeOrganization) return;
    await apiRequest(`/api/v1/organizations/${activeOrganization.id}/members/${memberId}`, {
      method: "DELETE",
    });
    setMembers((current) => current.filter((member) => member.id !== memberId));
  }

  return (
    <section>
      <h1>Organizations</h1>
      {error && <p role="alert" className="form-error">{error}</p>}
      <form onSubmit={createOrganization}>
        <label>Organization name<input value={name} onChange={(event) => setName(event.target.value)} required /></label>
        <label>Slug<input value={slug} onChange={(event) => setSlug(event.target.value)} /></label>
        <button type="submit">Create organization</button>
      </form>
      <ul>
        {organizations.map((organization) => (
          <li key={organization.id}>
            {organization.name} ({organization.role})
            <button type="button" onClick={() => void switchOrganization(organization.id)}>Switch</button>
          </li>
        ))}
      </ul>
      {activeOrganization && (
        <section>
          <h2>Members</h2>
          <form onSubmit={addMember}>
            <label>Registered member email<input type="email" value={memberEmail} onChange={(event) => setMemberEmail(event.target.value)} required /></label>
            <select value={memberRole} onChange={(event) => setMemberRole(event.target.value)}>
              <option value="MEMBER">MEMBER</option>
              <option value="ADMIN">ADMIN</option>
            </select>
            <button type="submit">Add member</button>
          </form>
          <ul>
            {members.map((member) => (
              <li key={member.id}>
                {member.email} ({member.role})
                <select value={member.role} onChange={(event) => void updateMember(member.id, event.target.value)}>
                  <option value="MEMBER">MEMBER</option>
                  <option value="ADMIN">ADMIN</option>
                </select>
                <button type="button" onClick={() => void removeMember(member.id)}>Remove</button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </section>
  );
}
