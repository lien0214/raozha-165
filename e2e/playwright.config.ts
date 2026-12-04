import { defineConfig } from "@playwright/test";

// 跑之前整套要先起來：make up && make seed（或 make e2e，它會自己起）
export const WEB_URL = process.env.RAOZHA_WEB_URL ?? `http://localhost:${process.env.RAOZHA_PORT_WEB ?? 3000}`;
export const API_URL = process.env.RAOZHA_API_URL ?? `http://localhost:${process.env.RAOZHA_PORT_API ?? 8000}`;

export default defineConfig({
  testDir: "./tests",
  timeout: 30_000,
  retries: process.env.CI ? 1 : 0,
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: { baseURL: WEB_URL, trace: "retain-on-failure", screenshot: "only-on-failure" },
  projects: [{ name: "chromium", use: { browserName: "chromium" } }],
});
