import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { sanitizeMathml } from "../../../src/pages/revise/mathml";
import { richText } from "../../../src/ui";
import { NEUTRAL_SHEET } from "../../sheetFixture";

describe("sanitizeMathml", () => {
  it("keeps real MathML from Temml", () => {
    const formula = NEUTRAL_SHEET.sections[1]!.blocks[0]!.body.mathml;
    const out = sanitizeMathml(formula);
    expect(out).toContain("<math");
    expect(out).toContain("<mfrac");
    expect(out).not.toContain("<annotation");
  });

  it("drops scripts, handlers, links, styles and foreign elements", () => {
    const dirty =
      '<math onclick="x()"><mrow><mi>a</mi><mtext>&lt;img src=x onerror=x()&gt;</mtext><script>alert(1)</script><a href="javascript:x()"><mi>b</mi></a>' +
      '<mi style="color:red" mathvariant="bold">c</mi><foreignObject><img src=x onerror=x()></foreignObject>' +
      "</mrow></math>";
    const out = sanitizeMathml(dirty)!;
    expect(out).toContain('mathvariant="bold"');
    expect(out).not.toMatch(/<script|onclick|href|style=|<img|foreign/i);
    // Escaped text stays text.
    expect(out).toContain("&lt;img");
  });

  it("refuses input with no math root", () => {
    expect(sanitizeMathml('<img src=x onerror="x()">')).toBeNull();
    expect(sanitizeMathml(undefined)).toBeNull();
    expect(sanitizeMathml("")).toBeNull();
  });
});

describe("richText", () => {
  it("bolds **text** and leaves everything else as plain text", () => {
    const { container } = render(<p>{richText("A **widget** is <b>made</b> **")}</p>);
    expect(container.querySelectorAll("strong")).toHaveLength(1);
    expect(container.querySelector("b")).toBeNull();
    expect(container.textContent).toBe("A widget is <b>made</b> **");
  });
});
