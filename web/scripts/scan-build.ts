// Scans the web build for loads from another host, unlisted absolute URLs and key-shaped strings
// (LEGAL 3.4, owner's rule 2, T6.1). Run: node scripts/scan-build.ts [dist/client]
import { readdirSync, readFileSync, statSync } from "node:fs";
import { join, relative } from "node:path";
import { fileURLToPath } from "node:url";

/** One problem found in the build: for a URL only its origin, for a key only the pattern's name. */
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
// Named, so a finding reports which pattern matched and never any part of the match.
const KEY_PATTERNS: [string, RegExp][] = [
  ["openrouter-key", /sk-or-v1-[A-Za-z0-9]{16,}/g],
  ["sk-key", /\bsk-[A-Za-z0-9_-]{20,}/g],
  ["aws-key", /\bAKIA[0-9A-Z]{16}\b/g],
  ["github-token", /\bgh[pousr]_[A-Za-z0-9]{30,}/g],
  ["private-key", /-----BEGIN [A-Z ]*PRIVATE KEY-----/g],
  ["key-parameter", /[?&](?:apikey|api_key|key|token)=[A-Za-z0-9_-]{12,}/gi],
  ["bearer-token", /\bBearer\s+[A-Za-z0-9._-]{20,}/g],
];
// A reviewed prefix names a host and a path, so an entry such as "https://" cannot pass every URL.
const ALLOW_PREFIX = /^https?:\/\/[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+\/\S+$/;

/** Return a URL's origin only, so a path or query (which may hold a key) is never printed. */
export function originOf(url: string): string {
  try {
    return new URL(url.startsWith("//") ? `https:${url}` : url).origin;
  } catch {
    return "(unparsable URL)";
  }
}

/** Return every finding in one file's text. */
export function scanText(file: string, text: string, allow: AllowEntry[]): Finding[] {
  const findings: Finding[] = [];
  const loaded = new Set<string>();
  for (const pattern of LOAD_PATTERNS) {
    for (const match of text.matchAll(pattern)) {
      const url = match[1] ?? "";
      loaded.add(url);
      findings.push({ file, kind: "load", value: originOf(url) });
    }
  }
  for (const match of text.matchAll(ABSOLUTE)) {
    const url = match[0];
    if (loaded.has(url) || allow.some((entry) => url.startsWith(entry.prefix))) continue;
    findings.push({ file, kind: "url", value: originOf(url) });
  }
  for (const [name, pattern] of KEY_PATTERNS) {
    const count = [...text.matchAll(pattern)].length;
    for (let i = 0; i < count; i++) findings.push({ file, kind: "key", value: name });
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
    if (!ALLOW_PREFIX.test(entry.prefix)) throw new Error("An allowlist prefix needs a host and a path.");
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
