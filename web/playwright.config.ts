// Playwright runs the end-to-end test through Caddy on https://localhost:8443 (Chromium only).
import { defineConfig, devices } from "@playwright/test";

export default defineConfig({
  testDir: "e2e",
  fullyParallel: false,
  workers: 1,
  retries: 0,
  reporter: [["list"]],
  use: {
    baseURL: "https://localhost:8443",
    // Caddy's internal certificate authority is not in the system trust store (skip_install_trust).
    ignoreHTTPSErrors: true,
    // Locally a signed browser can stand in through KOF_BROWSER_CHANNEL (for example "msedge").
    channel: process.env.KOF_BROWSER_CHANNEL || undefined,
  },
  projects: [{ name: "chromium", use: { ...devices["Desktop Chrome"] } }],
});
