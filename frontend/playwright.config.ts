import { defineConfig } from "@playwright/test";

export default defineConfig({
  testDir: "./e2e",
  fullyParallel: false,
  workers: 1,
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  timeout: 60000,
  use: {
    baseURL: "http://localhost:4200",
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
  },
  webServer: [
    {
      command:
        "cd ../backend && rm -f db.sqlite3 && export DJANGO_USE_SQLITE=1 CELERY_TASK_ALWAYS_EAGER=1 USE_IN_MEMORY_CHANNEL_LAYER=1 && python manage.py migrate --noinput && python manage.py seed_demo && python manage.py runserver 8000 --noreload",
      url: "http://localhost:8000/api/dashboard/stats/",
      reuseExistingServer: !process.env.CI,
      timeout: 120000,
    },
    {
      command: "PORT=4200 npm start",
      url: "http://localhost:4200",
      reuseExistingServer: !process.env.CI,
      timeout: 180000,
    },
  ],
});
