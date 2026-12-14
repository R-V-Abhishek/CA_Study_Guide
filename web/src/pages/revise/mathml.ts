/**
 * `body.mathml` comes from the API (Temml, at load time). It is still treated as untrusted:
 * only MathML elements and presentation attributes survive, rebuilt node by node, so no
 * script, event handler, link, style, foreign element or raw HTML can reach the page.
 */
const MATHML = "http://www.w3.org/1998/Math/MathML";

const ELEMENTS = new Set([
  "math",
  "semantics",
  "mrow",
  "mi",
  "mn",
  "mo",
  "ms",
  "mtext",
  "mspace",
  "mfrac",
  "msqrt",
  "mroot",
  "msub",
  "msup",
  "msubsup",
  "munder",
  "mover",
  "munderover",
  "mmultiscripts",
  "mprescripts",
  "none",
  "mtable",
  "mtr",
  "mtd",
  "mpadded",
  "mphantom",
  "menclose",
  "mstyle",
  "merror",
]);

const ATTRIBUTES = new Set([
  "display",
  "mathvariant",
  "mathsize",
  "displaystyle",
  "scriptlevel",
  "stretchy",
  "symmetric",
  "fence",
  "separator",
  "lspace",
  "rspace",
  "largeop",
  "movablelimits",
  "accent",
  "accentunder",
  "linethickness",
  "columnalign",
  "rowalign",
  "columnspacing",
  "rowspacing",
  "columnlines",
  "rowlines",
  "frame",
  "width",
  "height",
  "depth",
  "voffset",
  "notation",
  "minsize",
  "maxsize",
  "form",
  "columnspan",
  "rowspan",
  "scriptminsize",
  "scriptsizemultiplier",
]);

function clean(source: Element, into: Document): Element | null {
  if (source.namespaceURI !== MATHML) return null;
  const name = source.localName;
  if (!ELEMENTS.has(name)) return null;
  const copy = into.createElementNS(MATHML, name);
  for (const attribute of Array.from(source.attributes)) {
    if (attribute.namespaceURI === null && ATTRIBUTES.has(attribute.name)) {
      // Length attributes and enums only: never a url, a quote or markup.
      if (/^[\w.%\s-]*$/.test(attribute.value)) copy.setAttribute(attribute.name, attribute.value);
    }
  }
  for (const child of Array.from(source.childNodes)) {
    if (child.nodeType === 3) {
      copy.appendChild(into.createTextNode(child.textContent ?? ""));
    } else if (child.nodeType === 1) {
      const kept = clean(child as Element, into);
      if (kept) copy.appendChild(kept);
    }
  }
  return copy;
}

/** The sanitised MathML as a string, or null when the input holds no `<math>` root. */
export function sanitizeMathml(input: unknown): string | null {
  if (typeof input !== "string" || input.length === 0) return null;
  const parsed = new DOMParser().parseFromString(input, "text/html");
  const root = parsed.body.querySelector("math");
  if (!root) return null;
  const fresh = document.implementation.createHTMLDocument("");
  const math = clean(root, fresh);
  if (!math) return null;
  // `annotation` and `annotation-xml` are dropped (not in ELEMENTS), so only the rendering stays.
  const holder = fresh.createElement("div");
  holder.appendChild(math);
  return holder.innerHTML;
}
