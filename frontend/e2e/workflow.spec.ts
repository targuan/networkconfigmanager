import { test, expect } from "@playwright/test";
import { forceEnglish, login } from "./helpers";

test.describe("Critical workflow", () => {
  test.beforeEach(async ({ page }) => {
    await forceEnglish(page);
  });

  test("create a device revision, diff it, then promote it to push", async ({
    page,
  }) => {
    await login(page, "operator", "operator123");

    // Open a device from the list
    await page.goto("/devices");
    const row = page
      .getByRole("row")
      .filter({ hasText: "PAR-DC1-LEAF01" })
      .first();
    await row.getByRole("button", { name: "Open" }).click();
    await page.waitForURL(/\/devices\/\d+$/);

    // The device already has an intended v1 revision
    await expect(
      page.getByText("Intended", { exact: true }).first(),
    ).toBeVisible();

    // Create a new revision on the device
    await page.getByRole("button", { name: "New revision" }).click();
    await page
      .locator("#revision-content")
      .fill(
        "hostname PAR-DC1-LEAF01\nvlan 100\n   name PROD-WEB\nvlan 1000\n   name NEW\n",
      );
    await page.locator("#revision-comment").fill("Add VLAN 1000");
    await page
      .locator(".modal-footer")
      .getByRole("button", { name: "Create" })
      .click();
    await expect(page.locator(".modal-footer")).toBeHidden();

    // v2 appears in the revisions list
    const rowV2 = page
      .getByRole("row")
      .filter({ hasText: "Add VLAN 1000" })
      .first();
    await expect(rowV2).toBeVisible();

    // Diff of v2 against the running config of the device
    await rowV2.getByRole("button", { name: "Diff" }).click();
    await expect(page.locator("#diff-base")).toBeVisible();
    await expect(page.locator("app-diff-viewer").first()).toBeVisible();
    await page.getByRole("button", { name: "Close diff" }).click();

    // Promote v2 to intended: triggers the push task on the device
    await rowV2.getByRole("button", { name: "Promote to intended" }).click();
    await expect(page.getByText(/promoted to intended/).first()).toBeVisible();
    await expect(rowV2.getByText("Intended", { exact: true })).toBeVisible();
  });

  test("operator reorders and submits a change control from pending tasks", async ({
    page,
  }) => {
    await login(page, "operator", "operator123");

    await page.goto("/tasks?status=pending");
    const pendingTasks = page.locator('clr-dg-row input[type="checkbox"]');
    await expect(pendingTasks).toHaveCount(2);
    await pendingTasks.nth(0).check();
    await pendingTasks.nth(1).check();
    await page.getByRole("button", { name: /Create a Change Control/ }).click();
    await page.locator("#field-3").fill("E2E test change control");
    await page
      .getByRole("button", { name: "Create the Change Control" })
      .click();
    await page.waitForURL("**/change-controls/*");

    const taskCards = page.locator('[data-task-id][draggable="true"]');
    await expect(taskCards).toHaveCount(2);
    const taskDiffs = page.locator("[data-task-id] app-diff-viewer");
    await expect(taskDiffs).toHaveCount(2);

    await taskCards.nth(0).locator(".card-header-toggle").click();
    await expect(taskCards.nth(0).locator("app-diff-viewer")).toBeHidden();
    await expect(taskCards.nth(1).locator("app-diff-viewer")).toBeVisible();

    await page
      .getByRole("button", { name: "Collapse all", exact: true })
      .click();
    await expect(taskDiffs.nth(0)).toBeHidden();
    await expect(taskDiffs.nth(1)).toBeHidden();
    await page.getByRole("button", { name: "Expand all", exact: true }).click();
    await expect(taskDiffs.nth(0)).toBeVisible();
    await expect(taskDiffs.nth(1)).toBeVisible();

    const originalOrder = await taskCards.evaluateAll((cards) =>
      cards.map((card) => card.getAttribute("data-task-id")),
    );
    const dataTransfer = await page.evaluateHandle(() => new DataTransfer());
    await taskCards.nth(0).dispatchEvent("dragstart", { dataTransfer });
    await taskCards.nth(1).dispatchEvent("dragover", { dataTransfer });
    const reorderResponse = page.waitForResponse(
      (response) =>
        response.url().endsWith("/reorder-tasks/") &&
        response.request().method() === "POST",
    );
    await taskCards.nth(1).dispatchEvent("drop", { dataTransfer });
    expect((await reorderResponse).status()).toBe(200);

    await expect
      .poll(() =>
        taskCards.evaluateAll((cards) =>
          cards.map((card) => card.getAttribute("data-task-id")),
        ),
      )
      .toEqual([originalOrder[1], originalOrder[0]]);
    await expect(page.getByText("Task order updated.")).toBeVisible();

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

  test("operator creates a stepped task and runs it in a change control", async ({
    page,
  }) => {
    page.on("dialog", (dialog) => dialog.accept());
    await login(page, "operator", "operator123");

    await page.goto("/tasks");
    await page.getByRole("button", { name: "New stepped task" }).click();
    await page.locator("#stepped-device").selectOption({ index: 0 });
    await page.locator("#stepped-description").fill("E2E stepped OS upgrade");
    await page.getByRole("button", { name: "Add wait step" }).click();
    await page.locator("#step-wait-seconds-1").fill("60");
    await page.getByRole("button", { name: "Create stepped task" }).click();
    await page.waitForURL(/\/tasks\/\d+$/);

    await expect(page.locator("app-task-steps .task-step")).toHaveCount(2);
    await expect(page.getByText("Fixed delay", { exact: true })).toBeVisible();

    await page.goto("/tasks?status=pending");
    const steppedRow = page
      .getByRole("row")
      .filter({ hasText: "E2E stepped OS upgrade" });
    await steppedRow.locator('input[type="checkbox"]').check();
    await page.getByRole("button", { name: /Create a Change Control/ }).click();
    await page.locator("#field-3").fill("E2E stepped change control");
    await page
      .getByRole("button", { name: "Create the Change Control" })
      .click();
    await page.waitForURL("**/change-controls/*");
    const changeControlUrl = page.url();

    await expect(page.locator("app-task-steps .task-step")).toHaveCount(2);
    await page.getByRole("button", { name: "Submit for approval" }).click();
    await expect(
      page.getByText("Pending approval", { exact: true }).first(),
    ).toBeVisible();

    await page.evaluate(() => localStorage.clear());
    await login(page, "approver", "approver123");
    await page.goto(changeControlUrl);
    await page.getByRole("checkbox", { name: /I have reviewed/ }).check();
    await page.getByRole("button", { name: "Approve", exact: true }).click();
    await expect(
      page.getByText("Approved", { exact: true }).first(),
    ).toBeVisible();
    await page
      .getByRole("button", { name: "Execute the Change Control" })
      .click();

    await expect(
      page.getByText("Executing", { exact: true }).first(),
    ).toBeVisible({ timeout: 30000 });
    await expect(
      page.getByText("Waiting", { exact: true }).first(),
    ).toBeVisible({ timeout: 30000 });
    await expect(page.locator("app-task-steps .task-step")).toHaveCount(2);
    await expect(page.getByText("Resume at:", { exact: false })).toBeVisible();
  });

  test("operator creates an OS upgrade with the five steps", async ({
    page,
  }) => {
    await login(page, "operator", "operator123");
    await page.goto("/tasks");
    await page.getByRole("button", { name: "New stepped task" }).click();
    await page.locator("#stepped-device").selectOption({ index: 0 });
    await page.locator("#stepped-kind").selectOption("os_upgrade");
    await page
      .locator("#os-image-url")
      .fill("https://images.example.com/eos-4.32.1F.bin");
    await page.locator("#os-target-version").fill("4.32.1F");
    await page.locator("#os-probe-interval").fill("1");
    await page.locator("#os-max-wait").fill("30");
    await page.getByRole("button", { name: "Create stepped task" }).click();
    await page.waitForURL(/\/tasks\/\d+$/);

    await expect(page.locator("app-task-steps .task-step")).toHaveCount(5);
    await expect(page.getByText("download_os", { exact: true })).toBeVisible();
    await expect(
      page.getByText("set_boot_variable", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText("request_reboot", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText("Wait for device to return", { exact: true }),
    ).toBeVisible();
    await expect(
      page.getByText("verify_compliance", { exact: true }),
    ).toBeVisible();
  });
});
