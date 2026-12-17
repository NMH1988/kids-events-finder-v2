// Scans the web build for loads from another host, unlisted absolute URLs and key-shaped strings
// (LEGAL 3.4, owner's rule 2, T6.1). Run: node scripts/scan-build.ts [dist/client]
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

/** One problem found in the build. */
export interface Finding {
  file: string;
  kind: "load" | "url" | "key";
  value: string;
}

/** One reviewed absolute URL prefix that may appear without being loaded. */
export interface AllowEntry {
  prefix: string;
  reason: string;
}

const SCANNED = /\.(html|js|mjs|css|json|webmanifest|svg|txt|map)$/i;
const ABSOLUTE = /(?:https?:)?\/\/[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+(?::\d+)?[^\s"'`)<>\\]*/g;
// Places where a URL is loaded by the browser, not only shown.
const LOAD_PATTERNS: RegExp[] = [
  /\bsrc\s*=\s*["']?\s*((?:https?:)?\/\/[^"'\s>]+)/gi,
  /<link\b[^>]*\bhref\s*=\s*["']?\s*((?:https?:)?\/\/[^"'\s>]+)/gi,
  /\burl\(\s*["']?\s*((?:https?:)?\/\/[^"')\s]+)/gi,
  /\bimport\s*\(\s*["'`]((?:https?:)?\/\/[^"'`]+)/gi,
  /\bfrom\s*["']((?:https?:)?\/\/[^"']+)/gi,
  /\bimport\s*["']((?:https?:)?\/\/[^"']+)/gi,
  /\bimportScripts\s*\(\s*["'`]((?:https?:)?\/\/[^"'`]+)/gi,
  /\bfetch\s*\(\s*["'`]((?:https?:)?\/\/[^"'`]+)/gi,
  /["']?url["']?\s*:\s*["']((?:https?:)?\/\/[^"']+)["']\s*,\s*["']?revision["']?/gi,
];
const KEY_PATTERNS: RegExp[] = [
  /sk-or-v1-[A-Za-z0-9]{16,}/g,
  /\bsk-[A-Za-z0-9_-]{20,}/g,
  /\bAKIA[0-9A-Z]{16}\b/g,
  /\bgh[pousr]_[A-Za-z0-9]{30,}/g,
  /-----BEGIN [A-Z ]*PRIVATE KEY-----/g,
  /[?&](?:apikey|api_key|key|token)=[A-Za-z0-9_-]{12,}/gi,
  /\bBearer\s+[A-Za-z0-9._-]{20,}/g,
];

/** Return every finding in one file's text. */
export function scanText(file: string, text: string, allow: AllowEntry[]): Finding[] {
  const findings: Finding[] = [];
  const loaded = new Set<string>();
  for (const pattern of LOAD_PATTERNS) {
    for (const match of text.matchAll(pattern)) {
      const url = match[1] ?? "";
      loaded.add(url);
      findings.push({ file, kind: "load", value: url });
    }
  }
  for (const match of text.matchAll(ABSOLUTE)) {
    const url = match[0];
    if (loaded.has(url) || allow.some((entry) => url.startsWith(entry.prefix))) continue;
    findings.push({ file, kind: "url", value: url });
  }
  for (const pattern of KEY_PATTERNS) {
    for (const match of text.matchAll(pattern)) {
      findings.push({ file, kind: "key", value: `${match[0].slice(0, 6)}…` });
    }
  }
  return findings;
}

/** Return every file under a folder, recursively. */
function filesUnder(folder: string): string[] {
  return readdirSync(folder).flatMap((name) => {
    const path = join(folder, name);
    return statSync(path).isDirectory() ? filesUnder(path) : [path];
  });
}

/** Scan a build folder and return all findings. */
export function scanFolder(folder: string, allow: AllowEntry[]): Finding[] {
  return filesUnder(folder)
    .filter((path) => SCANNED.test(path))
    .flatMap((path) => scanText(relative(folder, path), readFileSync(path, "utf8"), allow));
}

/** Read the reviewed list of absolute URLs. */
export function loadAllowlist(path: string): AllowEntry[] {
  const parsed = JSON.parse(readFileSync(path, "utf8")) as { entries: AllowEntry[] };
  for (const entry of parsed.entries) {
    if (!entry.prefix || !entry.reason) throw new Error("Every allowlist entry needs a prefix and a reason.");
  }
  return parsed.entries;
}

/** Scan the build named on the command line and exit with 1 on any finding. */
function main(): void {
  const here = fileURLToPath(new URL(".", import.meta.url));
  const folder = process.argv[2] ?? join(here, "..", "dist", "client");
  const findings = scanFolder(folder, loadAllowlist(join(here, "..", "scan-allowlist.json")));
  for (const f of findings) console.log(`${f.kind.toUpperCase()} ${f.file}: ${f.value}`);
  console.log(findings.length ? `${findings.length} finding(s)` : "build scan: clean");
  process.exitCode = findings.length ? 1 : 0;
}

if (process.argv[1] && fileURLToPath(import.meta.url) === process.argv[1]) main();
