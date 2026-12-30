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

  test("language selector is aligned and changes language", async ({
    page,
  }) => {
    await login(page, "operator", "operator123");
    const trigger = page.locator(".language-trigger");
    await expect(trigger).toBeVisible();

    const searchBox = await page.locator(".search-input").boundingBox();
    const triggerBox = await trigger.boundingBox();
    if (!searchBox || !triggerBox) {
      throw new Error("Search or language trigger is not visible");
    }
    const searchCenter = searchBox.y + searchBox.height / 2;
    const triggerCenter = triggerBox.y + triggerBox.height / 2;
    expect(Math.abs(searchCenter - triggerCenter)).toBeLessThan(3);

    await trigger.click();
    await page.getByRole("menuitem", { name: "FR", exact: true }).click();
    await expect(page.locator("html")).toHaveAttribute("lang", "fr");

    await trigger.click();
    await page.getByRole("menuitem", { name: "EN", exact: true }).click();
    await expect(page.locator("html")).toHaveAttribute("lang", "en");
  });
});
