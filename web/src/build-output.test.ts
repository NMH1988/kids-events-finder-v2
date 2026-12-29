// The prerendered start page holds the AI notice from packages/meta/meta.json, so the notice
// shows even when the API is down or JavaScript is off (LEGAL 4.1, T6.1). Run after the build.
import { readFileSync } from "node:fs";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import meta from "@kof/meta/meta.json";

const dist = join(import.meta.dirname, "..", "dist", "client");

/** Undo the HTML escaping React applies to text. */
function unescapeHtml(text: string): string {
  return text
    .replaceAll("&#x27;", "'")
    .replaceAll("&quot;", '"')
    .replaceAll("&lt;", "<")
    .replaceAll("&gt;", ">")
    .replaceAll("&amp;", "&");
}

describe("the prerendered start page", () => {
  it("contains the AI notice word for word", () => {
    const html = unescapeHtml(readFileSync(join(dist, "index.html"), "utf8"));
    expect(html).toContain(meta.ai_notice);
    expect(html).toContain('data-testid="ai-notice"');
  });

  it("is a static page with no server-side endpoint needed", () => {
    const html = readFileSync(join(dist, "index.html"), "utf8");
    expect(html.startsWith("<!DOCTYPE html>")).toBe(true);
    expect(html).toContain('<html lang="en">');
  });

  it("has no inline script that touches the browser's storage (LEGAL 3.2)", () => {
    for (const file of ["index.html", "_shell.html"]) {
      const html = readFileSync(join(dist, file), "utf8");
      expect(html, file).not.toMatch(/sessionStorage|localStorage|indexedDB|document\.cookie/);
    }
  });

  it("has an SPA shell for every other path", () => {
    const shell = readFileSync(join(dist, "_shell.html"), "utf8");
    expect(shell).toContain('<html lang="en">');
  });
});
