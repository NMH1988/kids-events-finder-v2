// Unit tests of the build scanner: planted loads, unlisted URLs and fake keys fail (T6.1).
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { describe, expect, it } from "vitest";
import { loadAllowlist, originOf, scanFolder, scanText } from "./scan-build";

const allow = loadAllowlist(join(import.meta.dirname, "..", "scan-allowlist.json"));

describe("scanText", () => {
  it("fails on a script loaded from another host", () => {
    const html = '<script src="https://cdn.example.com/lib.js"></script>';
    expect(scanText("a.html", html, allow).map((f) => f.kind)).toEqual(["load"]);
  });

  it("fails on every kind of load from another host", () => {
    const planted = [
      '<link rel="stylesheet" href="//fonts.example.com/a.css">',
      "body{background:url(https://img.example.com/x.png)}",
      'import("https://esm.example.com/m.js")',
      'import x from "https://esm.example.com/m.js"',
      'importScripts("https://cdn.example.com/w.js")',
      'fetch("https://api.example.com/track")',
      '{"url":"https://cdn.example.com/a.js","revision":"1"}',
    ];
    for (const text of planted) {
      expect(scanText("x", text, allow).some((f) => f.kind === "load"), text).toBe(true);
    }
  });

  it("fails on a load even when its host is on the reviewed list", () => {
    const html = '<img src="https://react.dev/errors/logo.png">';
    expect(scanText("a.html", html, allow).map((f) => f.kind)).toEqual(["load"]);
  });

  it("fails on an unlisted absolute URL that is only text", () => {
    const js = 'const help = "https://unknown.example.org/page";';
    expect(scanText("a.js", js, allow)).toEqual([
      { file: "a.js", kind: "url", value: "https://unknown.example.org" },
    ]);
  });

  it("passes the reviewed namespace and error-decoder URLs", () => {
    const js = 'n="http://www.w3.org/2000/svg";e="https://react.dev/errors/"+c;';
    expect(scanText("a.js", js, allow)).toEqual([]);
  });

  it("fails on key-shaped strings without printing them", () => {
    // Built from parts, so the test file itself never holds a key-shaped string.
    const planted = `const k="${["sk", "or", "v1", "0123456789abcdef".repeat(2)].join("-")}";`;
    const findings = scanText("a.js", planted, allow);
    expect(findings.map((f) => f.kind)).toContain("key");
    expect(JSON.stringify(findings)).not.toContain("0123456789abcdef0123");
  });

  it("fails on a URL that carries a key parameter", () => {
    const planted = "/api?apikey=ABCDEFGHIJKLMNOP";
    expect(scanText("a.js", planted, allow)).toEqual([{ file: "a.js", kind: "key", value: "key-parameter" }]);
  });

  it("prints only the origin of a URL and only the name of a key pattern", () => {
    const planted = 'fetch("https://api.example.com/v1?apikey=ABCDEFGHIJKLMNOP")';
    const printed = JSON.stringify(scanText("a.js", planted, allow));
    expect(printed).toContain("https://api.example.com");
    expect(printed).toContain("key-parameter");
    expect(printed).not.toContain("ABCDEF");
    expect(printed).not.toContain("/v1");
  });

  it("passes same-origin paths", () => {
    const html = '<script type="module" src="/assets/index.js"></script><link href="/a.css">';
    expect(scanText("a.html", html, allow)).toEqual([]);
  });
});

describe("scanFolder", () => {
  it("scans nested files of a build folder", () => {
    const dir = mkdtempSync(join(tmpdir(), "scan-"));
    writeFileSync(join(dir, "index.html"), '<script src="https://cdn.example.com/x.js"></script>');
    writeFileSync(join(dir, "image.png"), "https://ignored.example.com/");
    expect(scanFolder(dir, allow)).toHaveLength(1);
  });
});

describe("loadAllowlist", () => {
  /** Write an allowlist with one entry and return its path. */
  function listWith(prefix: string, reason: string): string {
    const file = join(mkdtempSync(join(tmpdir(), "allow-")), "allow.json");
    writeFileSync(file, JSON.stringify({ entries: [{ prefix, reason }] }));
    return file;
  }

  it("requires a reason for every entry", () => {
    expect(() => loadAllowlist(listWith("https://x.example/a", ""))).toThrow();
  });

  it("refuses a prefix without a host and a path, which would pass every URL", () => {
    for (const prefix of ["https://", "//", "https://example.com", "https://example.com/", "https://localhost/a"]) {
      expect(() => loadAllowlist(listWith(prefix, "r")), prefix).toThrow();
    }
    expect(loadAllowlist(listWith("https://x.example/a", "r"))).toHaveLength(1);
  });
});

describe("originOf", () => {
  it("keeps only the scheme and host", () => {
    expect(originOf("//cdn.example.com/x.js?token=abc")).toBe("https://cdn.example.com");
    expect(originOf("http://a.example:8080/p")).toBe("http://a.example:8080");
  });
});
