import { test, expect } from "@playwright/test";
import { forceEnglish, login } from "./helpers";

test.describe("Login", () => {
  test.beforeEach(async ({ page }) => {
    await forceEnglish(page);
  });

  test("operator can sign in and reach the dashboard", async ({ page }) => {
    await login(page, "operator", "operator123");
    await expect(
      page.getByText("operator", { exact: true }).first(),
    ).toBeVisible();
  });

  test("invalid credentials show an error", async ({ page }) => {
    await page.goto("/login");
    await page.getByLabel("Username").fill("operator");
    await page.getByLabel("Password").fill("wrong-password");
    await page.getByRole("button", { name: "Sign in" }).click();
    await expect(
      page.getByText(/No active account found|Invalid credentials/),
    ).toBeVisible();
  });
});
