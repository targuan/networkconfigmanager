import { test, expect } from "@playwright/test";
import { forceEnglish, login } from "./helpers";

const overview = {
  available: true,
  workers: [
    {
      name: "celery@worker-1",
      status: "online",
      pool: "prefork",
      concurrency: 4,
      active_tasks: 1,
      reserved_tasks: 1,
      scheduled_tasks: 1,
      uptime: 123,
      pid: 42,
    },
  ],
  tasks: [
    {
      id: "active-task-id",
      name: "configmanager.tasks.sync_device_running_config",
      worker: "celery@worker-1",
      state: "active",
      eta: null,
      retries: 0,
      queue: "celery",
    },
    {
      id: "reserved-task-id",
      name: "configmanager.tasks.refresh_task_diff",
      worker: "celery@worker-1",
      state: "reserved",
      eta: null,
      retries: 1,
      queue: "celery",
    },
    {
      id: "scheduled-task-id",
      name: "configmanager.detect_drift",
      worker: "celery@worker-1",
      state: "scheduled",
      eta: null,
      retries: 0,
      queue: null,
    },
  ],
  error: null,
  warnings: [],
};

test.describe("Celery administration", () => {
  test.beforeEach(async ({ page }) => {
    await forceEnglish(page);
  });

  test("admin can view workers and tasks", async ({ page }) => {
    await page.route("**/api/celery/", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify(overview),
      });
    });

    await login(page, "admin", "admin123");
    await page.getByRole("link", { name: "Celery", exact: true }).click();
    await page.waitForURL("**/celery");

    await expect(
      page.getByRole("heading", { name: "Celery administration" }),
    ).toBeVisible();
    const workerRow = page
      .getByRole("row")
      .filter({ hasText: "celery@worker-1" })
      .first();
    await expect(workerRow).toBeVisible();
    await expect(workerRow).toContainText("prefork");
    await expect(workerRow).toContainText("Online");

    await expect(
      page.getByRole("row").filter({ hasText: "active-task-id" }),
    ).toBeVisible();
    await expect(
      page.getByRole("row").filter({ hasText: "reserved-task-id" }),
    ).toBeVisible();
    await expect(
      page.getByRole("row").filter({ hasText: "scheduled-task-id" }),
    ).toBeVisible();
  });

  test("shows a graceful state when workers are unavailable", async ({
    page,
  }) => {
    await page.route("**/api/celery/", async (route) => {
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          available: false,
          workers: [],
          tasks: [],
          error: "Celery workers are unavailable.",
          warnings: [],
        }),
      });
    });

    await login(page, "admin", "admin123");
    await page.goto("/celery");

    const unavailableMessage = page.getByText(
      "Celery workers are unavailable.",
      { exact: true },
    );
    await expect(unavailableMessage).toBeVisible();
    await expect(unavailableMessage).toHaveCount(1);
    await expect(
      page.getByRole("heading", { name: "Workers", exact: true }),
    ).toHaveCount(0);
  });

  test("non-admin cannot access the Celery page", async ({ page }) => {
    await login(page, "operator", "operator123");
    await expect(
      page.getByRole("link", { name: "Celery", exact: true }),
    ).toHaveCount(0);
    await page.goto("/celery");
    await page.waitForURL("**/dashboard");
  });
});
