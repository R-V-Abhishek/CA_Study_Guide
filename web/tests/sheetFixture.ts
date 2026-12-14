/**
 * A NEUTRAL, invented revision sheet (widgets and rates; never ICAI text) covering every block
 * kind, for Vitest and Playwright while the sheets API is still being built. It mirrors
 * tests/sheets/fixtures/neutral_sheet.json in the Python suite.
 */
import temml from "temml";
import type { components } from "../src/api/generated";

type SheetOut = components["schemas"]["SheetOut"];
type SheetList = components["schemas"]["SheetList"];

export const DOC = 9001;
const at = "2026-12-14T09:00:00Z";
const concept = {
  id: 41,
  path: "Demo/Unit 1",
  title: "NEUTRAL DEMO UNIT",
  paper: 1,
  kind: "unit",
} as const;

const rate = temml.renderToString(String.raw`\text{Rate}=\frac{\text{Widgets}}{\text{Hours}}`, {
  displayMode: true,
});

export const NEUTRAL_SHEET: SheetOut = {
  id: 7,
  concept,
  title: "Neutral demo unit",
  status: "published",
  format_version: 1,
  generated_at: at,
  drafted_by: "demo-drafter",
  verified_by: "demo-verifier",
  published_at: at,
  stale: false,
  exam: {
    attempts: 2,
    of_attempts: 6,
    marks: "14",
    questions: [
      { item_id: 501, attempt: "2026-05", label: "Q4(b)", marks: "8" },
      { item_id: 502, attempt: "2025-11", label: "Q2(a)", marks: "6" },
    ],
  },
  resolved_to_unit: true,
  examiner_said: [
    {
      comment_id: 31,
      attempt: "2026-05",
      label: "Q4(b)",
      text: "Invented comment: candidates named the rate but did not say which period it covered.",
      item_id: 501,
    },
  ],
  weightage: { section: "I", low: "10", high: "15", observed_share: "12.4", n: 6 },
  sections: [
    {
      number: "1",
      title: "Widgets",
      subtitle: "What a widget is and how it is counted",
      cites: [{ document_id: DOC, page: 1, folio: "1.1" }],
      exam: {
        attempts: 1,
        of_attempts: 6,
        marks: "8",
        questions: [{ item_id: 501, attempt: "2026-05", label: "Q4(b)", marks: "8" }],
      },
      blocks: [
        {
          id: 101,
          ordinal: 1,
          kind: "key_idea",
          body: { text: "A **widget** is counted once, when it is made." },
          cites: [{ document_id: DOC, page: 1, folio: "1.1" }],
        },
        {
          id: 102,
          ordinal: 2,
          kind: "memory_aid",
          body: { form: "mnemonic", text: "**M**ake, **M**ark, **M**ove.", encodes: "1.1" },
          cites: [],
        },
        {
          id: 103,
          ordinal: 3,
          kind: "terms",
          body: {
            label: "Key terms",
            terms: [
              { term: "Widget", definition: "A small made item." },
              { term: "Batch", definition: "A set of widgets made together." },
            ],
          },
          cites: [{ document_id: DOC, page: 1, folio: "1.1" }],
        },
        {
          id: 104,
          ordinal: 4,
          kind: "table",
          body: {
            caption: "Two kinds",
            row_header: "Kind",
            columns: ["Made by", "Counted when"],
            rows: [
              { label: "Hand", cells: ["A person", "Finished"] },
              { label: "Machine", cells: ["A press", "Ejected"] },
            ],
          },
          cites: [{ document_id: DOC, page: 2, folio: null }],
        },
        {
          id: 105,
          ordinal: 5,
          kind: "flow",
          body: {
            label: "Counting",
            layout: "decision",
            steps: [
              {
                id: "a",
                text: "Is it finished?",
                children: [
                  { id: "b", text: "Count it", edge: "Yes" },
                  { id: "c", text: "Leave it", edge: "No" },
                ],
              },
            ],
          },
          cites: [{ document_id: DOC, page: 2, folio: null }],
        },
      ],
    },
    {
      number: "2",
      title: "Rates",
      subtitle: "How fast widgets are made",
      cites: [{ document_id: DOC, page: 3, folio: "1.3" }],
      exam: null,
      blocks: [
        {
          id: 201,
          ordinal: 6,
          kind: "formula",
          body: {
            label: "Rate",
            tex: String.raw`\text{Rate}=\frac{\text{Widgets}}{\text{Hours}}`,
            where: [{ symbol: "Hours", meaning: "Time worked" }],
            mathml: rate,
          },
          cites: [{ document_id: DOC, page: 3, folio: "1.3" }],
        },
        {
          id: 202,
          ordinal: 7,
          kind: "example",
          body: {
            title: "Rate of a shift",
            given: "40 widgets in 8 hours.",
            grid: { columns: ["Widgets", "Hours"], rows: [["40", "8"]] },
            steps: ["Rate = 40 / 8"],
            answer: "5 widgets an hour",
          },
          cites: [{ document_id: DOC, page: 3, folio: "1.3" }],
        },
        {
          id: 203,
          ordinal: 8,
          kind: "entries",
          body: {
            caption: "Record a sale",
            lines: [
              { side: "dr", account: "Cash", amount: "100" },
              { side: "cr", account: "Sales", amount: "100" },
            ],
            narration: "Sale for cash",
          },
          cites: [{ document_id: DOC, page: 4, folio: "1.4" }],
        },
        {
          id: 204,
          ordinal: 9,
          kind: "pitfall",
          body: { text: "Do not count a widget twice.", comment_ids: [31] },
          cites: [{ document_id: DOC, page: 4, folio: "1.4" }],
        },
        {
          id: 205,
          ordinal: 10,
          kind: "hook",
          body: { text: "Asked as a short question on the rate.", exam_item_ids: [501] },
          cites: [{ document_id: DOC, page: 3, folio: "1.3" }],
        },
        {
          id: 206,
          ordinal: 11,
          kind: "printed",
          body: { printed: "Rate = Hours / Widgets", standard: "Rate = Widgets / Hours" },
          cites: [{ document_id: DOC, page: 3, folio: "1.3" }],
        },
      ],
    },
  ],
  omitted: [{ topic: null, reason: "Image-only pages" }],
};

export const NEUTRAL_LIST: SheetList = {
  paper: 1,
  format_version: 1,
  generated_at: at,
  entries: [
    {
      id: 7,
      concept,
      title: "Neutral demo unit",
      status: "published",
      blocks: 11,
      exam_marks: "14",
      exam_attempts: 2,
      updated_at: at,
    },
    {
      id: 8,
      concept: { ...concept, id: 42, path: "Demo/Unit 2", title: "Second demo unit" },
      title: "Second demo unit",
      status: "published",
      blocks: 4,
      exam_marks: "0",
      exam_attempts: 0,
      updated_at: at,
    },
  ],
};

/** A one-pixel PNG, so the source page renders without the real page-image endpoint. */
export const PIXEL_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg==",
  "base64",
);
