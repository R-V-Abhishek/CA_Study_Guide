import { render } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { describe, expect, it } from "vitest";
import DesignGallery from "../../../src/pages/design/DesignGallery";
import * as ui from "../../../src/ui";

// U11: the gallery must show every component export. Compare counts so a new export without
// a gallery section fails here, and guard against both sides being zero.
describe("design gallery", () => {
  const components = Object.entries(ui)
    .filter(([name, value]) => typeof value === "function" && /^[A-Z]/.test(name))
    .map(([name]) => name);

  it("has a section for every component export", () => {
    const { container } = render(
      <MemoryRouter>
        <DesignGallery />
      </MemoryRouter>,
    );
    const headings = [...container.querySelectorAll(".gallery-section > h2")].map(
      (h) => h.textContent,
    );
    expect(components.length).toBeGreaterThan(0);
    expect(headings.length).toBeGreaterThan(0);
    expect(headings).toHaveLength(components.length);
    for (const name of components) expect(headings).toContain(name);
  });

  it("renders real MathML", () => {
    const { container } = render(
      <MemoryRouter>
        <DesignGallery />
      </MemoryRouter>,
    );
    expect(container.querySelectorAll("math").length).toBeGreaterThanOrEqual(3);
  });
});
