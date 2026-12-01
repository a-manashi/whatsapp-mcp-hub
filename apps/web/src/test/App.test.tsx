import { expect, test } from "vitest";
import { MemoryRouter } from "react-router-dom";
import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import App from "../app/App";
import { AuthProvider } from "../auth/AuthContext";

function renderApp(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider
        initialLoading={false}
        initialUser={{
          id: "00000000-0000-0000-0000-000000000001",
          email: "demo@example.com",
          first_name: "Demo",
          last_name: "Admin",
          is_active: true,
          email_verified: true,
        }}
      >
        <App />
      </AuthProvider>
    </MemoryRouter>,
  );
}

test("dashboard renders demonstration shell", () => {
  renderApp("/overview");
  expect(screen.getByText("Good morning, Demo Admin")).toBeInTheDocument();
  expect(screen.getAllByText("Demonstration data").length).toBeGreaterThan(0);
});

test("sidebar navigation opens a placeholder", async () => {
  renderApp("/overview");
  await userEvent.click(screen.getByRole("link", { name: "Contacts" }));
  expect(screen.getByRole("heading", { name: "Contacts" })).toBeInTheDocument();
});

test("unknown route renders not found", () => {
  renderApp("/missing");
  expect(screen.getByRole("heading", { name: "Page not found" })).toBeInTheDocument();
});
