// Starts uvicorn and Caddy for the end-to-end test and keeps everything they print.
import { type ChildProcess, spawn } from "node:child_process";
import { join } from "node:path";
import { request } from "@playwright/test";

export const ROOT = join(import.meta.dirname, "..", "..");
export const BASE_URL = "https://localhost:8443";
const PYTHON =
  process.env.KOF_PYTHON ?? (process.platform === "win32" ? ".venv/Scripts/python.exe" : "python");
const CADDY = process.env.KOF_CADDY ?? "caddy";

/** A started process and everything it printed. */
export interface Server {
  process: ChildProcess;
  output: string[];
}

/** Start a command from the repository root and record its stdout and stderr. */
function start(command: string, args: string[]): Server {
  const child = spawn(command, args, { cwd: ROOT, stdio: ["ignore", "pipe", "pipe"] });
  const output: string[] = [];
  child.stdout?.on("data", (chunk: Buffer) => output.push(chunk.toString()));
  child.stderr?.on("data", (chunk: Buffer) => output.push(chunk.toString()));
  return { process: child, output };
}

/** Start the API (python -m api.serve: one worker, no access log). */
export function startApi(): Server {
  return start(PYTHON, ["-m", "api.serve"]);
}

/** Start Caddy with the committed local Caddyfile. */
export function startCaddy(): Server {
  return start(CADDY, ["run", "--config", "Caddyfile", "--adapter", "caddyfile"]);
}

/** Wait until a URL through Caddy answers with the wanted status. */
export async function waitForStatus(path: string, status: number, timeoutMs = 30_000): Promise<void> {
  const context = await request.newContext({ baseURL: BASE_URL, ignoreHTTPSErrors: true });
  const deadline = Date.now() + timeoutMs;
  try {
    while (Date.now() < deadline) {
      try {
        if ((await context.get(path)).status() === status) return;
      } catch {
        // Not up yet.
      }
      await new Promise((resolve) => setTimeout(resolve, 250));
    }
    throw new Error(`${path} did not answer ${status} in time`);
  } finally {
    await context.dispose();
  }
}

/** True once the process has ended, by its own exit or by a signal (then exitCode stays null). */
export function hasExited(process: ChildProcess): boolean {
  return process.exitCode !== null || process.signalCode !== null;
}

/** Stop a process and wait for it to exit; safe to call again, and forced after five seconds. */
export async function stop(server: Server | undefined): Promise<void> {
  if (!server || hasExited(server.process)) return;
  const exited = new Promise((resolve) => server.process.once("exit", resolve));
  server.process.kill();
  const timer = setTimeout(() => server.process.kill("SIGKILL"), 5_000);
  await exited;
  clearTimeout(timer);
}
