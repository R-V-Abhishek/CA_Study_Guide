import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { texText } from "../../../src/pages/revise/texText";

const html = (tex: string) => render(<>{texText(tex)}</>).container.innerHTML;

describe("texText", () => {
  it.each([
    ["\\text{NCI}", "NCI"],
    ["PV_{\\text{loan}}", "PV<sub>loan</sub>"],
    ["\\text{CF}_1", "CF<sub>1</sub>"],
    ["A_s, A_t", "A<sub>s</sub>, A<sub>t</sub>"],
    ["\\sum P^+, \\sum L^-", "ΣP<sup>+</sup>, ΣL<sup>-</sup>"],
    ["\\text{PV}(\\text{LP})", "PV(LP)"],
    ["10\\%", "10%"],
    ["\\Delta S", "ΔS"],
    ["\\sigma_1, \\beta_{j}, \\rho", "σ<sub>1</sub>, β<sub>j</sub>, ρ"],
    ["\\bar{d}", "d\u0304"],
    ["\\unknown x", "\\unknown x"],
    ["Hours", "Hours"],
  ])("draws %s", (tex, expected) => expect(html(tex)).toBe(expected));
});
