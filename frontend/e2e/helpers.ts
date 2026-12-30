import { Page, expect } from "@playwright/test";

export async function forceEnglish(page: Page): Promise<void> {
  await page.addInitScript(() => {
    window.localStorage.setItem("ncm_language", "en");
  });
}

export async function login(
  page: Page,
  username: string,
  password: string,
): Promise<void> {
  await page.goto("/login");
  await page.getByLabel("Username").fill(username);
  await page.getByLabel("Password").fill(password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await page.waitForURL("**/dashboard");
  await expect(page.getByRole("heading", { name: "Overview" })).toBeVisible();
}

export async function logout(page: Page): Promise<void> {
  await page.locator(".header-actions .user-dropdown button").first().click();
  await page.getByRole("button", { name: "Sign out" }).click();
  await page.waitForURL("**/login");
  await expect(page.getByRole("button", { name: "Sign in" })).toBeVisible();
}
