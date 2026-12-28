import { test, expect } from "@playwright/test";
import { forceEnglish, login } from "./helpers";

test.describe("Critical workflow", () => {
  test.beforeEach(async ({ page }) => {
    await forceEnglish(page);
  });

  test("create a configlet and assign it to a device", async ({ page }) => {
    await login(page, "operator", "operator123");

    // Create a new configlet through the UI
    await page.goto("/configlets/new");
    await page.locator("#field-18").fill("E2E-Test-Configlet");
    await page.locator("#field-19").selectOption("eos");
    await page
      .locator("#field-21")
      .fill("hostname E2E\nvlan 999\n   name E2E\n");
    await page.getByRole("button", { name: "Create configlet" }).click();
    await page.waitForURL("**/configlets/*");

    // Assign it to a device
    await page.goto("/devices");
    const row = page
      .getByRole("row")
      .filter({ hasText: "PAR-DC1-LEAF01" })
      .first();
    await row.getByRole("button", { name: "Open" }).click();
    await page.waitForURL("**/devices/*");

    await page.getByRole("button", { name: "Configlet", exact: true }).click();
    // Configlets already linked to another device are not offered (one-to-one)
    await expect(
      page.locator("#assign-configlet option", {
        hasText: "EOS-Spine-DC1-Standard",
      }),
    ).toHaveCount(0);
    await page.locator("#assign-configlet").selectOption({
      label: "E2E-Test-Configlet (v1 \u2014 Arista EOS)",
    });
    await page.getByRole("button", { name: "Assign and create task" }).click();

    await expect(page.locator(".modal-footer")).toBeHidden();
    await expect(
      page.getByText("E2E-Test-Configlet", { exact: false }).first(),
    ).toBeVisible();
  });

  test("operator creates and submits a change control from a pending task", async ({
    page,
  }) => {
    await login(page, "operator", "operator123");

    await page.goto("/tasks");
    await page.locator('clr-dg-row input[type="checkbox"]').first().check();
    await page.getByRole("button", { name: /Create a Change Control/ }).click();
    await page.locator("#field-3").fill("E2E test change control");
    await page
      .getByRole("button", { name: "Create the Change Control" })
      .click();
    await page.waitForURL("**/change-controls/*");

    await page.getByRole("button", { name: "Submit for approval" }).click();
    await expect(
      page.getByText("Pending approval", { exact: true }).first(),
    ).toBeVisible();
  });

  test("approver reviews, approves and executes a change control", async ({
    page,
  }) => {
    await login(page, "approver", "approver123");

    await page.goto("/change-controls/1");
    await page.getByRole("checkbox", { name: /I have reviewed/ }).check();
    await page.getByRole("button", { name: "Approve", exact: true }).click();
    await expect(
      page.getByText("Approved", { exact: true }).first(),
    ).toBeVisible();

    await page
      .getByRole("button", { name: "Execute the Change Control" })
      .click();
    await expect(
      page.getByText("Executed", { exact: true }).first(),
    ).toBeVisible({ timeout: 30000 });
  });
});
