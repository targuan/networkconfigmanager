import { test, expect } from "@playwright/test";
import { forceEnglish, login } from "./helpers";

test.describe("User management (admin)", () => {
  test.beforeEach(async ({ page }) => {
    await forceEnglish(page);
  });

  test("admin can create a user with multiple roles and edit it", async ({
    page,
  }) => {
    await login(page, "admin", "admin123");

    await page.getByRole("link", { name: "Users" }).click();
    await page.waitForURL("**/users");
    await expect(
      page.getByRole("heading", { name: "User management" }),
    ).toBeVisible();
    await expect(
      page.getByRole("row").filter({ hasText: "operator" }).first(),
    ).toBeVisible();

    // Create a user with two roles
    await page.getByRole("button", { name: "Add user" }).click();
    await page.locator("#user-username").fill("e2e-user");
    await page.locator("#user-email").fill("e2e@ncm.local");
    await page.locator("#user-first-name").fill("E2E");
    await page.locator("#user-last-name").fill("User");
    await page.locator("#user-password").fill("e2epassword123");
    await page.locator('label[for="role-operator"]').click();
    await page.locator('label[for="role-approver"]').click();
    await page
      .locator(".modal-footer")
      .getByRole("button", { name: "Save" })
      .click();
    await expect(page.locator(".modal-footer")).toBeHidden();

    const row = page.getByRole("row").filter({ hasText: "e2e-user" }).first();
    await expect(row).toBeVisible();
    await expect(row.getByText("Operator", { exact: true })).toBeVisible();
    await expect(row.getByText("Approver", { exact: true })).toBeVisible();

    // Edit: remove the approver role and deactivate the account
    await row.getByRole("button", { name: "Edit" }).click();
    await page.locator('label[for="role-approver"]').click();
    await page.locator('label[for="user-active"]').click();
    await page
      .locator(".modal-footer")
      .getByRole("button", { name: "Save" })
      .click();
    await expect(page.locator(".modal-footer")).toBeHidden();
    await expect(row.getByText("Inactive", { exact: true })).toBeVisible();
    await expect(row.getByText("Approver", { exact: true })).toHaveCount(0);
  });

  test("non-admin cannot access the users page", async ({ page }) => {
    await login(page, "operator", "operator123");
    await expect(page.getByRole("link", { name: "Users" })).toHaveCount(0);
    await page.goto("/users");
    await page.waitForURL("**/dashboard");
  });
});
