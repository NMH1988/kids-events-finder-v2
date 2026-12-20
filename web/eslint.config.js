// ESLint for the web app: recommended JavaScript and strict TypeScript rules.
import js from "@eslint/js";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", ".tanstack", "src/routeTree.gen.ts", "test-results", "playwright-report"] },
  js.configs.recommended,
  ...tseslint.configs.strict,
  {
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
    rules: {
      // Nothing may be written into an HTML sink from a string (Trusted Types, LEGAL 3.4).
      "no-restricted-syntax": [
        "error",
        { selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']", message: "No raw HTML." },
        { selector: "AssignmentExpression[left.property.name='innerHTML']", message: "No innerHTML." },
        { selector: "AssignmentExpression[left.property.name='outerHTML']", message: "No outerHTML." },
        {
          selector: "AssignmentExpression[left.computed=true][left.property.value=/^(inner|outer)HTML$/]",
          message: "No innerHTML or outerHTML.",
        },
        { selector: "AssignmentExpression[left.property.name=/^src[dD]oc$/]", message: "No srcdoc." },
        { selector: "JSXAttribute[name.name=/^src[dD]oc$/]", message: "No srcdoc." },
        {
          selector: "Property[key.name='dangerouslySetInnerHTML'], Property[key.value='dangerouslySetInnerHTML']",
          message: "No raw HTML.",
        },
        {
          selector: "CallExpression[callee.property.name=/^(insertAdjacentHTML|createContextualFragment|setHTMLUnsafe)$/]",
          message: "No HTML from a string.",
        },
        {
          selector: "CallExpression[callee.object.name='document'][callee.property.name=/^(write|writeln)$/]",
          message: "No document.write.",
        },
      ],
      "no-eval": "error",
      "no-implied-eval": "error",
      "no-new-func": "error",
    },
  },
);
