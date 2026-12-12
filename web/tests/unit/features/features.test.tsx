import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { Schemas } from "../../../src/api/client";
import { ItemView, SourcePage } from "../../../src/features";

type ItemDetail = Schemas["ItemDetail"];

const base: ItemDetail = {
  id: 1,
  document: { id: 9, title: "Sample RTP", category: "rtp", paper: 1, attempt: null },
  parent_item_id: null,
  kind: "mcq",
  number: "1",
  marks: "2",
  excerpt: "",
  primary_concept: null,
  tag_status: "tagged",
  status: "published",
  outdated: true,
  question_text: "Inventories are measured at?",
  answer_text: null,
  mcq_options: ["Cost", "Lower of cost and NRV", "NRV", "Fair value"],
  mcq_key: "B",
  pages: { document_id: 9, start: 1, end: 1 },
  answer_pages: null,
  blocks: [{ document_id: 9, page_no: 1, bbox: [72, 100, 300, 120] }],
  children: [],
  tags: [],
  tag_note: null,
  outdated_reason: "Superseded by a later amendment",
  links: [],
  open_flags: 0,
  notes: 0,
};

describe("ItemView", () => {
  it("shows the outdated reason and marks the key option once the answer is shown", () => {
    render(<ItemView item={base} showAnswer />);
    expect(screen.getByText("Superseded by a later amendment")).toBeTruthy();
    expect(screen.getByText("Correct option: B")).toBeTruthy();
    const key = screen.getByText("Lower of cost and NRV");
    expect(key.className).toContain("option-key");
    expect(screen.getByText("Cost").className).not.toContain("option-key");
  });

  it("hides the key option while the answer is hidden", () => {
    render(<ItemView item={base} showAnswer={false} />);
    expect(screen.queryByText("Correct option: B")).toBeNull();
    expect(screen.getByText("Lower of cost and NRV").className).not.toContain("option-key");
  });
});

describe("SourcePage", () => {
  it("shows a loading skeleton, then the highlight once the image loads", () => {
    const { container } = render(
      <SourcePage documentId={9} page={1} label="Source page 1" highlights={base.blocks} />,
    );
    expect(screen.getByRole("status", { name: "Loading source page" })).toBeTruthy();
    const img = screen.getByAltText("Source page 1");
    Object.defineProperty(img, "naturalWidth", { value: 1240 });
    Object.defineProperty(img, "naturalHeight", { value: 1754 });
    fireEvent.load(img);
    expect(screen.queryByRole("status", { name: "Loading source page" })).toBeNull();
    expect(container.querySelectorAll(".source-page-mark")).toHaveLength(1);
  });

  it("reports an image that fails and offers to retry", () => {
    render(<SourcePage documentId={9} page={2} label="Source page 2" />);
    fireEvent.error(screen.getByAltText("Source page 2"));
    expect(screen.getByRole("alert").textContent).toContain("could not be loaded");
    fireEvent.click(screen.getByRole("button", { name: "Try again" }));
    expect(screen.queryByRole("alert")).toBeNull();
  });
});
