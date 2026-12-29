import { test, expect } from "@playwright/test";
import { forceEnglish, login } from "./helpers";

test.describe("Device task actions", () => {
  test.beforeEach(async ({ page }) => {
    await forceEnglish(page);
  });

  test("bulk apply intended config then cancel the created task", async ({
    page,
  }) => {
    await login(page, "operator", "operator123");

    // Select two devices on the list and force intended config tasks
    await page.goto("/devices");
    const checkboxes = page.locator('clr-dg-row input[type="checkbox"]');
    await checkboxes.nth(0).check();
    await checkboxes.nth(1).check();
    await page.getByRole("button", { name: /Apply intended/ }).click();
    await expect(page.getByText(/task\(s\) created/).first()).toBeVisible();

    // Open the most recent pending task and cancel it
    await page.goto("/tasks");
    const firstRow = page.locator("clr-dg-row").first();
    await firstRow.getByRole("button", { name: "View diff" }).click();
    await page.waitForURL("**/tasks/*");

    page.on("dialog", (dialog) => dialog.accept());
    await page.getByRole("button", { name: "Cancel task" }).click();
    await expect(page.getByText("Task cancelled.").first()).toBeVisible();
    await expect(
      page.getByText("Cancelled", { exact: true }).first(),
    ).toBeVisible();
  });
});
