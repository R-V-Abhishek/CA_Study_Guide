import { render } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { richText } from "../../../src/ui";

const html = (text: string) => render(<>{richText(text)}</>).container.innerHTML;

describe("richText", () => {
  it.each([
    ["**Bold** and *Some Case* (SC)", "<strong>Bold</strong> and <em>Some Case</em> (SC)"],
    ["(*Some Case*, SC)", "(<em>Some Case</em>, SC)"],
    ["C* is the cut-off; keep those above C*", "C* is the cut-off; keep those above C*"],
    ["5,354* due; * approximation", "5,354* due; * approximation"],
    ["Goodwill** and (*not required)", "Goodwill** and (*not required)"],
    ["<b>x</b>", "&lt;b&gt;x&lt;/b&gt;"],
  ])("draws %s", (text, expected) => expect(html(text)).toBe(expected));
});
