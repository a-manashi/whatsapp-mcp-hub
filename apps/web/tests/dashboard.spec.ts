import { expect, test } from "@playwright/test";

const apiBaseUrl = process.env.E2E_API_BASE_URL ?? "http://127.0.0.1:8002";

test("authenticated dashboard, organizations, and logout work", async ({ page }) => {
  await page.goto("/overview");
  await expect(page).toHaveURL(/\/login$/);
  await expect(page.getByRole("heading", { name: "Sign in" })).toBeVisible();

  const suffix = `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  const email = `playwright-${suffix}@example.com`;
  const password = "StrongPassword123";

  await page.goto("/register");
  await page.getByLabel("First name").fill("Playwright");
  await page.getByLabel("Last name").fill("User");
  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Create account" }).click();
  await expect(page).toHaveURL(/\/login$/);

  await page.getByLabel("Email").fill(email);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page).toHaveURL(/\/overview$/);
  await expect(page.getByRole("complementary", { name: "Primary navigation" })).toBeVisible();

  await page.getByRole("link", { name: "Settings" }).click();
  await expect(page.getByRole("heading", { name: "Organizations" })).toBeVisible();
  await page.getByLabel("Organization name").fill(`Playwright Org ${suffix}`);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByText(new RegExp(`Playwright Org ${suffix} \\(OWNER\\)`))).toBeVisible();

  await page.getByLabel("Organization name").fill(`Second Org ${suffix}`);
  await page.getByRole("button", { name: "Create organization" }).click();
  await expect(page.getByText(new RegExp(`Second Org ${suffix} \\(OWNER\\)`))).toBeVisible();
  const secondOrganizationRow = page.getByRole("listitem").filter({
    hasText: `Second Org ${suffix} (OWNER)`,
  });
  await secondOrganizationRow.getByRole("button", { name: "Switch" }).click();
  const secondOrganizationId = await page
    .getByLabel("Organization selector")
    .locator("option:checked")
    .getAttribute("value");
  await expect(page.getByLabel("Organization selector")).toHaveValue(secondOrganizationId ?? "");

  const memberEmail = `member-${suffix}@example.com`;
  const memberRegistration = await page.request.post(`${apiBaseUrl}/api/v1/auth/register`, {
    data: {
      email: memberEmail,
      password,
      first_name: "Browser",
      last_name: "Member",
    },
  });
  expect(memberRegistration.status()).toBe(201);
  await page.getByLabel("Registered member email").fill(memberEmail);
  await page.getByRole("button", { name: "Add member" }).click();
  const memberRow = page.getByRole("listitem").filter({ hasText: `${memberEmail} (MEMBER)` });
  await expect(memberRow).toBeVisible();

  const unauthorizedMutation = await page.request.post(
    `${apiBaseUrl}/api/v1/organizations/${secondOrganizationId}/members`,
    { data: { email: memberEmail, role: "ADMIN" } },
  );
  expect(unauthorizedMutation.status()).toBe(401);
  await memberRow.getByRole("button", { name: "Remove" }).click();
  await expect(memberRow).toHaveCount(0);

  await page.reload();
  await expect(page.getByRole("heading", { name: "Organizations" })).toBeVisible();

  await page.goto("/unknown-route");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();

  await page.getByRole("button", { name: "Logout" }).click();
  await page.goto("/overview");
  await expect(page).toHaveURL(/\/login$/);
});
