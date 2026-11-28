import { expect, test } from "@playwright/test";
import { API_URL } from "../playwright.config";

test("api health", async ({ request }) => {
  const r = await request.get(`${API_URL}/api/health`);
  expect(r.ok()).toBeTruthy();
  expect(await r.json()).toEqual({ status: "ok", service: "api" });
});

test("api 擋掉未列在 CORS 的來源", async ({ request }) => {
  const r = await request.get(`${API_URL}/api/health`, { headers: { Origin: "https://evil.example" } });
  expect(r.headers()["access-control-allow-origin"]).toBeUndefined();
});
