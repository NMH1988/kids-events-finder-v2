// Unit tests of the CSP hash generator (TARGET_ARCHITECTURE 7.2, T6.1).
import { createHash } from "node:crypto";
import { describe, expect, it } from "vitest";
import { caddyImport, inlineScriptHashes } from "./csp";

/** Return the CSP hash expression of a script body. */
function hashOf(body: string): string {
  return `'sha256-${createHash("sha256").update(body).digest("base64")}'`;
}

describe("inlineScriptHashes", () => {
  it("hashes inline scripts and skips scripts with src", () => {
    const html = '<script>a()</script><script type="module" src="/x.js"></script><script data-x="">b()</script>';
    expect(inlineScriptHashes(html)).toEqual([hashOf("a()"), hashOf("b()")]);
  });

  it("ignores empty script elements", () => {
    expect(inlineScriptHashes("<script></script>")).toEqual([]);
  });
});

describe("caddyImport", () => {
  it("passes the hashes to the security headers snippet", () => {
    const text = caddyImport([hashOf("a()")]);
    expect(text).toContain(`import security_headers "${hashOf("a()")}"`);
  });

  it("refuses anything that is not a hash expression", () => {
    expect(() => caddyImport(["'unsafe-inline'"])).toThrow();
  });
});
