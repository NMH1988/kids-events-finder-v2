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
      ],
      "no-eval": "error",
      "no-implied-eval": "error",
      "no-new-func": "error",
    },
  },
);
