import { NavLink } from "react-router-dom";

const navItems = [
  ["Overview", "overview"], ["WhatsApp Accounts", "whatsapp-accounts"],
  ["Conversations", "conversations"], ["Contacts", "contacts"],
  ["MCP Connections", "mcp-connections"], ["Permissions", "permissions"],
  ["Automations", "automations"], ["Usage & Billing", "usage-billing"], ["Settings", "settings"],
] as const;

export function Sidebar() {
  return (
    <aside className="sidebar" aria-label="Primary navigation">
      <div className="brand"><span className="brand-mark" aria-hidden="true">W</span><div><strong>WhatsApp MCP Hub</strong><small>Workspace</small></div></div>
      <nav className="nav-list">
        {navItems.map(([label, path]) => (
          <NavLink key={path} to={`/${path}`} className={({ isActive }) => `nav-link${isActive ? " active" : ""}`}>{label}</NavLink>
        ))}
      </nav>
    </aside>
  );
}
