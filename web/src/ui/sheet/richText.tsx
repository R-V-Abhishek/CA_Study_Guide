import type { ReactNode } from "react";

// An asterisk touching a word outside the pair (`C*`, `5,354*`) is a symbol or a footnote mark.
const MARKS = /(\*\*[^*]+\*\*|(?<![\w*])\*[^\s*](?:[^*]*[^\s*])?\*(?![\w*]))/g;

/** Sheet text is plain text with `**bold**` and `*italic*` only; no other markup is interpreted. */
export function richText(text: string): ReactNode[] {
  // `split` with one group puts the marked parts at the odd places.
  return text.split(MARKS).map((part, i) => {
    if (i % 2 === 0) return part;
    return part.startsWith("**") ? (
      <strong key={i}>{part.slice(2, -2)}</strong>
    ) : (
      <em key={i}>{part.slice(1, -1)}</em>
    );
  });
}
