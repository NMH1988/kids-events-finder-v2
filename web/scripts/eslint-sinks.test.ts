// The ESLint rules refuse every HTML sink a string could reach (Trusted Types, LEGAL 3.4, T6.1).
import { ESLint } from "eslint";
import { join } from "node:path";
import { describe, expect, it } from "vitest";

const eslint = new ESLint({ cwd: join(import.meta.dirname, "..") });

/** Return the messages of the raw-HTML rule for a planted snippet. */
async function sinkErrors(code: string, file = "src/planted.tsx"): Promise<string[]> {
  const [result] = await eslint.lintText(code, { filePath: join(import.meta.dirname, "..", file) });
  return (result?.messages ?? []).filter((m) => m.ruleId === "no-restricted-syntax").map((m) => m.message);
}

describe("raw HTML sinks", () => {
  const planted = [
    "el.innerHTML = s;",
    'el["innerHTML"] = s;',
    'el["outerHTML"] = s;',
    "frame.srcdoc = s;",
    "el.insertAdjacentHTML('beforeend', s);",
    "range.createContextualFragment(s);",
    "document.write(s);",
    "document.writeln(s);",
    'createElement("div", { dangerouslySetInnerHTML: { __html: s } });',
    "const x = <div dangerouslySetInnerHTML={{ __html: s }} />;",
    "const y = <iframe srcDoc={s} />;",
    "el[`innerHTML`] = s;",
    "Object.assign(el, { innerHTML: s });",
    'el.setAttribute("srcdoc", s);',
    "window.document.write(s);",
    "Document.parseHTMLUnsafe(s);",
    'new DOMParser().parseFromString(s, "text/html");',
    'Object.assign(el, { "innerHTML": s });',
    "el.setAttribute(`srcdoc`, s);",
    'document["write"](s);',
    'window["document"].writeln(s);',
  ];
  for (const code of planted) {
    it(`refuses ${code}`, async () => {
      expect(await sinkErrors(`declare const el: any, frame: any, range: any, s: string, createElement: any, Document: any;\n${code}\n`)).not.toEqual([]);
    });
  }

  it("allows plain text content", async () => {
    expect(await sinkErrors("declare const el: any, s: string;\nel.textContent = s;\n")).toEqual([]);
  });
});
