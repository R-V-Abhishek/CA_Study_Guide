import type { ReactNode } from "react";

const GREEK: Record<string, string> = { Delta: "Δ", beta: "β", rho: "ρ", sigma: "σ" };

/**
 * A formula's symbol list is short TeX (`\text{NCI}`, `PV_{\text{loan}}`, `\sum B_g`). This
 * draws the few commands the sheets use as text with real subscripts; anything else is shown as
 * written.
 */
export function texText(tex: string): ReactNode[] {
  const parts: ReactNode[] = [];
  let rest = tex.replace(/\\sum\s*/g, "Σ").replace(/\\%/g, "%");
  // `\text{a}` and `\mathrm{a}` only set the font, so their content stands on its own. Inside a
  // script the braces must stay: `_{\text{a}}` becomes `_{a}`.
  rest = rest.replace(/\\(?:text|mathrm)\{([^{}]*)\}/g, "$1");
  rest = rest.replace(/\\bar\{(\w)\}/g, "$1\u0304");
  rest = rest.replace(/\\([A-Za-z]+)\s*/g, (command, name: string) => GREEK[name] ?? command);
  const script = /([_^])(?:\{([^{}]*)\}|([^\s{}]))/;
  for (let match = script.exec(rest); match; match = script.exec(rest)) {
    if (match.index > 0) parts.push(rest.slice(0, match.index));
    const body = match[2] ?? match[3];
    parts.push(
      match[1] === "_" ? (
        <sub key={parts.length}>{body}</sub>
      ) : (
        <sup key={parts.length}>{body}</sup>
      ),
    );
    rest = rest.slice(match.index + match[0].length);
  }
  if (rest) parts.push(rest);
  return parts;
}
