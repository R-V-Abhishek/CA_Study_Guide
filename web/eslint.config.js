import js from "@eslint/js";
import hooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

// F0 contract 7: pages and the shell use tokens only (Tailwind token utilities or ui/
// components). Raw colours and fonts belong in src/styles and src/ui.
const RAW_STYLE =
  "Use design tokens (ui/ components or token utilities), not raw colours or fonts.";
const tokenRules = [
  { selector: "Literal[value=/#[0-9a-fA-F]{3,8}\\b/]", message: RAW_STYLE },
  { selector: "TemplateElement[value.raw=/#[0-9a-fA-F]{3,8}\\b/]", message: RAW_STYLE },
  { selector: "Literal[value=/\\b(rgba?|hsla?|oklch|oklab|color-mix)\\(/]", message: RAW_STYLE },
  {
    selector:
      "Literal[value=/(^|\\s)(bg|text|border|fill|stroke|outline|ring|decoration|font|shadow)-\\[/]",
    message: RAW_STYLE,
  },
  {
    selector:
      "JSXAttribute[name.name='style'] Property[key.name=/^(color|background|backgroundColor|borderColor|fontFamily|fontSize|fill|stroke|boxShadow)$/]",
    message: RAW_STYLE,
  },
];

// F0 contract 8: tests select by role and accessible name.
const testIdRule = {
  selector: "JSXAttribute[name.name='data-testid']",
  message: "Select by role and name; add data-testid only when no role fits (with a comment).",
};

export default tseslint.config(
  {
    ignores: [
      "dist",
      "dist-test",
      "playwright-report",
      "test-results",
      "node_modules",
      "src/api/generated.ts",
    ],
  },
  js.configs.recommended,
  ...tseslint.configs.recommendedTypeChecked,
  {
    languageOptions: {
      parserOptions: { projectService: true, tsconfigRootDir: import.meta.dirname },
    },
    plugins: { "react-hooks": hooks },
    rules: {
      ...hooks.configs.recommended.rules,
      "no-restricted-syntax": ["error", testIdRule],
      "no-restricted-imports": [
        "error",
        {
          paths: [
            { name: "openapi-fetch", message: "Use api/client.ts (problems, CSRF, 401 handling)." },
          ],
        },
      ],
    },
  },
  {
    files: ["src/pages/**", "src/shell/**", "src/features/**"],
    rules: { "no-restricted-syntax": ["error", testIdRule, ...tokenRules] },
  },
  { files: ["src/api/client.ts"], rules: { "no-restricted-imports": "off" } },
  {
    files: ["**/*.js", "**/*.mjs"],
    ...tseslint.configs.disableTypeChecked,
    languageOptions: {
      parserOptions: { projectService: false, program: null, project: false },
      globals: { process: "readonly", console: "readonly", URL: "readonly", Buffer: "readonly" },
    },
  },
);
