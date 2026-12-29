// End to end through Caddy: the AI notice, hydration, zero CSP violations, same-origin requests,
// WCAG 2.2 AA, the exact headers and quiet logs (T6.1, LEGAL 2.7, 2.10, 3.4, 4.1).
import { readFileSync } from "node:fs";
import { join } from "node:path";
import AxeBuilder from "@axe-core/playwright";
import { expect, type Page, test } from "@playwright/test";
// Node loads the spec as an ES module, which needs the JSON import attribute.
import meta from "@kof/meta/meta.json" with { type: "json" };
import { BASE_URL, ROOT, type Server, startApi, startCaddy, stop, waitForStatus } from "./servers";

test.describe.configure({ mode: "serial" });

let api: Server | undefined;
let caddy: Server | undefined;

test.beforeAll(async () => {
  api = startApi();
  caddy = startCaddy();
  await waitForStatus("/api/v1/meta", 200);
});

test.afterAll(async () => {
  await stop(caddy);
  await stop(api);
});

/** Record CSP violations, console errors and every request URL of a page. */
function watch(page: Page) {
  const seen = { requests: [] as string[], consoleErrors: [] as string[] };
  page.on("request", (req) => seen.requests.push(req.url()));
  page.on("console", (msg) => {
    if (msg.type() === "error") seen.consoleErrors.push(msg.text());
  });
  return seen;
}

test.beforeEach(async ({ page }) => {
  await page.addInitScript(() => {
    const store: string[] = [];
    (window as unknown as { __csp: string[] }).__csp = store;
    document.addEventListener("securitypolicyviolation", (e) => {
      store.push(`${e.violatedDirective} ${e.blockedURI}`);
    });
  });
});

test("the start page shows the AI notice and hydrates with zero CSP violations", async ({ page }) => {
  const seen = watch(page);
  await page.goto("/");
  await expect(page.getByTestId("ai-notice")).toHaveText(meta.ai_notice);
  await expect(page.getByTestId("client-ready")).toBeAttached();
  const violations = await page.evaluate(() => (window as unknown as { __csp: string[] }).__csp);
  expect(violations).toEqual([]);
  expect(seen.consoleErrors).toEqual([]);
  expect(seen.requests.length).toBeGreaterThan(0);
  for (const url of seen.requests) expect(new URL(url).origin).toBe(BASE_URL);
});

test("nothing is stored on the device, also after leaving a page", async ({ page, context }) => {
  await page.goto("/");
  await expect(page.getByTestId("client-ready")).toBeAttached();
  // Leaving a page is when TanStack Router's scroll restoration would write to sessionStorage.
  await page.reload();
  await expect(page.getByTestId("client-ready")).toBeAttached();
  await page.goto("/no-such-page?age=3-5");
  await page.goto("/");
  await expect(page.getByTestId("client-ready")).toBeAttached();
  const stored = await page.evaluate(async () => ({
    session: Object.keys(sessionStorage),
    local: Object.keys(localStorage),
    databases: (await indexedDB.databases()).map((db) => db.name),
    caches: await caches.keys(),
  }));
  expect(stored).toEqual({ session: [], local: [], databases: [], caches: [] });
  expect(await context.cookies()).toEqual([]);
});

test("the start page has no WCAG 2.2 A or AA violation", async ({ page }) => {
  await page.goto("/");
  await expect(page.getByTestId("client-ready")).toBeAttached();
  const result = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22a", "wcag22aa"])
    .analyze();
  expect(result.violations).toEqual([]);
});

test("the notice shows with JavaScript off", async ({ browser }) => {
  const context = await browser.newContext({ javaScriptEnabled: false, ignoreHTTPSErrors: true });
  const page = await context.newPage();
  await page.goto(`${BASE_URL}/`);
  await expect(page.getByTestId("ai-notice")).toHaveText(meta.ai_notice);
  await context.close();
});

test("an unknown path gets the SPA shell", async ({ request }) => {
  const response = await request.get("/places");
  expect(response.status()).toBe(200);
  expect(await response.text()).toContain('<html lang="en">');
});

test("the page and the API have the exact security headers and no HSTS on localhost", async ({ request }) => {
  const hashes = /import security_headers "([^"]+)"/.exec(
    readFileSync(join(ROOT, ".caddy", "csp.caddy"), "utf8"),
  )?.[1];
  expect(hashes).toBeTruthy();
  const expected: Record<string, string> = {
    "content-security-policy":
      `default-src 'self'; script-src 'self' ${hashes}; style-src 'self'; img-src 'self' data:; ` +
      "font-src 'self'; connect-src 'self'; worker-src 'self'; frame-ancestors 'none'; " +
      "base-uri 'none'; form-action 'self'; object-src 'none'; trusted-types kof; " +
      "require-trusted-types-for 'script'; upgrade-insecure-requests",
    "x-content-type-options": "nosniff",
    "referrer-policy": "no-referrer",
    "permissions-policy":
      "accelerometer=(), autoplay=(), camera=(), display-capture=(), geolocation=(), " +
      "gyroscope=(), magnetometer=(), microphone=(), midi=(), payment=(), " +
      "publickey-credentials-get=(), usb=(), xr-spatial-tracking=()",
    "cross-origin-opener-policy": "same-origin",
    "cross-origin-resource-policy": "same-origin",
  };
  for (const path of ["/", "/api/v1/meta"]) {
    const headers = (await request.get(path)).headers();
    for (const [name, value] of Object.entries(expected)) expect(headers[name], `${path} ${name}`).toBe(value);
    expect(headers["strict-transport-security"]).toBeUndefined();
    expect(headers["server"]).toBeUndefined();
  }
});

test("a body over the limit is refused at Caddy", async ({ request }) => {
  const response = await request.post("/api/v1/meta", { data: "x".repeat(64 * 1024 + 1) });
  expect(response.status()).toBe(413);
  // FastAPI's own 413 carries this JSON body; Caddy's reply does not, so the limit held at Caddy.
  expect(await response.text()).not.toContain("request_too_large");
});

test("no query string reaches the uvicorn or Caddy output, also when the API is down", async ({ request }) => {
  expect((await request.get("/api/v1/meta?age=3-5")).status()).toBe(400);
  await stop(api);
  expect((await request.get("/api/v1/meta?age=3-5")).status()).toBe(502);
  await new Promise((resolve) => setTimeout(resolve, 500));
  const output = [...(api?.output ?? []), ...(caddy?.output ?? [])].join("");
  expect(output.length).toBeGreaterThan(0);
  expect(output).not.toContain("age=");
  expect(output).not.toContain("3-5");
});
