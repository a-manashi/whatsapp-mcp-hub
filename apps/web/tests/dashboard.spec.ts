import { expect, test } from "@playwright/test";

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

  await page.reload();
  await expect(page.getByRole("heading", { name: "Organizations" })).toBeVisible();

  await page.goto("/unknown-route");
  await expect(page.getByRole("heading", { name: "Page not found" })).toBeVisible();

  await page.getByRole("button", { name: "Logout" }).click();
  await page.goto("/overview");
  await expect(page).toHaveURL(/\/login$/);
});
