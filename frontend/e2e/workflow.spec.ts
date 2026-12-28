import { test, expect } from "@playwright/test";
import { forceEnglish, login } from "./helpers";

test.describe("Critical workflow", () => {
  test.beforeEach(async ({ page }) => {
    await forceEnglish(page);
  });

  test("create a configlet, assign it, then promote a revision to push", async ({
    page,
  }) => {
    await login(page, "operator", "operator123");

    // Create a new configlet through the UI
    await page.goto("/configlets/new");
    await page.locator("#field-18").fill("E2E-Test-Configlet");
    await page.locator("#field-19").selectOption("eos");
    await page
      .locator("#field-21")
      .fill("hostname E2E\nvlan 999\n   name E2E\n");
    await page.getByRole("button", { name: "Create configlet" }).click();
    await page.waitForURL(/\/configlets\/\d+$/);
    const configletUrl = page.url();

    // Assign it to a device (linkage only, no task yet)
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
    await page.getByRole("button", { name: "Assign configlet" }).click();

    await expect(page.locator(".modal-footer")).toBeHidden();
    await expect(
      page.getByText("E2E-Test-Configlet", { exact: false }).first(),
    ).toBeVisible();

    // Create a new revision on the configlet
    await page.goto(configletUrl);
    await page.getByRole("tab", { name: "Revision history" }).click();
    await page.getByRole("button", { name: "New revision" }).click();
    await page
      .locator("#revision-content")
      .fill("hostname E2E\nvlan 999\n   name E2E\nvlan 1000\n   name NEW\n");
    await page.locator("#revision-comment").fill("Add VLAN 1000");
    await page
      .locator(".modal-footer")
      .getByRole("button", { name: "Create" })
      .click();
    await expect(page.locator(".modal-footer")).toBeHidden();

    // Diff of v2 against the running config of the associated device
    const cardV2 = page
      .locator(".card")
      .filter({ hasText: "Add VLAN 1000" })
      .first();
    await cardV2.getByRole("button", { name: "Diff" }).click();
    await expect(page.locator("#diff-base")).toBeVisible();
    await expect(page.locator("app-diff-viewer")).toBeVisible();
    await page.getByRole("button", { name: "Close diff" }).click();

    // Promote v2 to intended: triggers the push task on the device
    await cardV2.getByRole("button", { name: "Promote to intended" }).click();
    await expect(page.getByText(/promoted to intended/).first()).toBeVisible();
    await expect(cardV2.getByText("Intended", { exact: true })).toBeVisible();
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
