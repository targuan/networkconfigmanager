import { test, expect } from "@playwright/test";
import { forceEnglish, login } from "./helpers";

test.describe("Global search", () => {
  test.beforeEach(async ({ page }) => {
    await forceEnglish(page);
  });

  test("header search shows a preview and links to the full results page", async ({
    page,
  }) => {
    await login(page, "operator", "operator123");

    await page.getByPlaceholder("Search...").fill("PAR-DC1");
    const dropdown = page.locator(".search-dropdown");
    await expect(dropdown.getByText("PAR-DC1-SPINE01").first()).toBeVisible();

    await page.getByRole("button", { name: /See all results/ }).click();
    await page.waitForURL(/\/search\?.*q=PAR-DC1/);
    await expect(
      page.getByRole("heading", { name: "Search", exact: true }),
    ).toBeVisible();
    await expect(page.getByText("PAR-DC1-SPINE01").first()).toBeVisible();
    await expect(page.getByText("PAR-DC1-LEAF01").first()).toBeVisible();
  });

  test("search page filters results by type", async ({ page }) => {
    await login(page, "operator", "operator123");
    await page.goto("/search?q=spine");
    await expect(page.getByText("PAR-DC1-SPINE01").first()).toBeVisible();

    await page.locator("select.clr-select").selectOption("configlets");
    await page.waitForURL(/type=configlets/);
    await expect(page.getByText("PAR-DC1-SPINE01")).toHaveCount(0);
    await expect(
      page.getByText("EOS-Spine-DC1-Standard").first(),
    ).toBeVisible();
  });
});
