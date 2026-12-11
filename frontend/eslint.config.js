import js from "@eslint/js";
import reactHooks from "eslint-plugin-react-hooks";
import globals from "globals";
import tseslint from "typescript-eslint";

export default tseslint.config(
  { ignores: ["dist", "playwright-report", "test-results", "src/api/schema.d.ts"] },
  {
    files: ["**/*.{ts,tsx}"],
    extends: [js.configs.recommended, ...tseslint.configs.strict],
    languageOptions: { globals: { ...globals.browser, ...globals.node } },
    plugins: { "react-hooks": reactHooks },
    rules: {
      ...reactHooks.configs.recommended.rules,
      "@typescript-eslint/no-unused-vars": ["error", { argsIgnorePattern: "^_", varsIgnorePattern: "^_" }],
      // Filing and model text is shown as plain text only (SPEC-006, rules of display).
      "no-restricted-syntax": [
        "error",
        {
          selector: "JSXAttribute[name.name='dangerouslySetInnerHTML']",
          message: "Render filing and model text as plain text.",
        },
        {
          selector: "MemberExpression[property.name='innerHTML']",
          message: "Render filing and model text as plain text.",
        },
      ],
      // Golden answers and unscored eval output never reach the UI (AGENTS.md, Data and Leakage Separation).
      "no-restricted-imports": [
        "error",
        {
          patterns: [
            {
              group: ["**/golden*", "**/results/**", "**/logs/**"],
              message: "Never import golden data or eval output.",
            },
          ],
        },
      ],
    },
  },
  {
    // Tests index into known fixtures.
    files: ["**/*.test.{ts,tsx}", "e2e/**/*.ts"],
    rules: { "@typescript-eslint/no-non-null-assertion": "off" },
  },
);
