/** Neutral analysis fixtures typed from the generated client (no ICAI text). */
import type { Schemas } from "../../../src/api/client";

export const GENERATED = "2026-12-13T09:30:00Z";
const base = { n: 6, rule_version: 1, generated_at: GENERATED };

const concept = (id: number, title: string, paper = 2): Schemas["ConceptRef"] => ({
  id,
  path: `P${paper}/M1/C${id}`,
  title,
  paper,
  kind: "chapter",
});

const doc = (id: number, attempt: string): Schemas["DocumentRef"] => ({
  id,
  title: `Suggested answers ${attempt}`,
  category: "suggested_answer",
  paper: 2,
  attempt,
});

export const CH_AUDIT = concept(11, "Audit planning");
export const CH_LEASES = concept(12, "Leases");

export const slotMap: Schemas["SlotMap"] = {
  ...base,
  paper: 2,
  attempts: [
    { attempt: "2024-05", document: doc(90, "2024-05"), descriptive_only: true },
    { attempt: "2025-05", document: doc(91, "2025-05"), descriptive_only: false },
  ],
  not_counted: 2,
  unattributed_marks: "6",
  rows: [
    {
      number: "Q1",
      ordinal: 1,
      compulsory: true,
      summary: "Q1 (compulsory): Audit planning in 2 of 2",
      cells: [
        {
          attempt: "2024-05",
          item_id: 501,
          marks: "16.00",
          kind: "descriptive",
          parts: ["(a)", "(b)"],
          choice_group: null,
          has_or: false,
          chapters: [{ chapter: CH_AUDIT, marks: "16.00", either: false }],
          source_papers: [],
          unattributed_marks: "0",
          pages: { document_id: 90, start: 3, end: 4 },
        },
        {
          attempt: "2025-05",
          item_id: 502,
          marks: "14",
          kind: "case_scenario",
          parts: [],
          choice_group: "4 of Q2-Q6",
          has_or: true,
          chapters: [
            { chapter: CH_LEASES, marks: "8", either: true },
            { chapter: CH_AUDIT, marks: "8", either: true },
          ],
          source_papers: [],
          unattributed_marks: "6",
          pages: { document_id: 91, start: 5, end: 5 },
        },
      ],
    },
    {
      number: "Q2",
      ordinal: 2,
      compulsory: false,
      summary: "Q2: Leases in 1 of 2",
      cells: [
        {
          attempt: "2025-05",
          item_id: 503,
          marks: null,
          kind: "mcq",
          parts: [],
          choice_group: null,
          has_or: false,
          chapters: [],
          source_papers: [1, 4],
          unattributed_marks: "0",
          pages: { document_id: 91, start: 9, end: 9 },
        },
      ],
    },
  ],
};

const stats = (
  chapter: Schemas["ConceptRef"],
  over: Partial<Schemas["ChapterStats"]> = {},
): Schemas["ChapterStats"] => ({
  chapter,
  asked: 5,
  n: 6,
  mean_marks: "12.5",
  min_marks: "0",
  max_marks: "20",
  last_asked: "2025-05",
  attempts_since: 1,
  trend: "up",
  per_attempt: [
    { attempt: "2024-05", marks: "20", either_marks: "0", items: 2 },
    { attempt: "2025-05", marks: "8", either_marks: "8", items: 1 },
  ],
  declared: { section: "I", low: "10", high: "20", share: "12" },
  abc: "A",
  study_pages: 40,
  marks_per_page: "0.31",
  type_mix: { mcq_marks: "4", descriptive_marks: "46", part_sizes: ["4", "6"] },
  skip_risk: [
    { attempt: "2024-05", marks_lost: "12" },
    { attempt: "2025-05", marks_lost: "0" },
  ],
  comments: 2,
  ...over,
});

export const chapterAnalysis: Schemas["ChapterAnalysis"] = {
  ...base,
  paper: 2,
  chapter_level: true,
  attempts: slotMap.attempts,
  chapters: [
    stats(CH_AUDIT),
    stats(CH_LEASES, {
      asked: 1,
      mean_marks: "1.3",
      max_marks: "8",
      trend: null,
      abc: "C",
      study_pages: null,
      marks_per_page: null,
      last_asked: null,
      attempts_since: null,
    }),
  ],
  sections: [
    { section: "I", low: "10", high: "20", observed: "31.5", outside: true, chapter_ids: [11] },
    { section: "II", low: "20", high: "30", observed: "25", outside: false, chapter_ids: [12] },
  ],
  abc_rule: "A: top 50% of cumulative mean marks, B: next 30%, C: the rest.",
  unattributed_marks: "6",
  not_counted: 0,
};

export const paper6Chapters: Schemas["ChapterAnalysis"] = {
  ...chapterAnalysis,
  paper: 6,
  chapter_level: false,
  chapters: [],
  sections: [],
};

export const provisions: Schemas["ProvisionAnalysis"] = {
  ...base,
  paper: 2,
  provisions: [
    { key: "SA:701", label: "SA 701", marks: "18", attempts: 4, items: 5, last_asked: "2025-05" },
  ],
  topics: [{ concept: CH_AUDIT, marks: "30", attempts: 5, items: 7 }],
};

export const overlap: Schemas["OverlapAnalysis"] = {
  ...base,
  paper: 2,
  rows: [
    { attempt: "2025-05", source: "rtp", covered: 8, examined: 6, share: 0.75, base_rate: 0.6 },
    { attempt: "2025-05", source: "mtp", covered: 0, examined: 0, share: null, base_rate: 0.6 },
  ],
  chapters: [
    {
      chapter: CH_AUDIT,
      base_rate: 0.83,
      rtp_covered: 5,
      rtp_examined: 4,
      mtp_covered: 3,
      mtp_examined: 3,
    },
  ],
};

export const risk: Schemas["MarksAtRisk"] = {
  ...base,
  papers: [{ paper: 2, expected_marks: "60", covered_marks: "24", coverage: 0.4 }],
  next: [
    {
      chapter: CH_AUDIT,
      expected_marks: "12.5",
      mastery: 0.3,
      attempts: 4,
      first_pass: true,
      marks_at_risk: "8.75",
    },
    {
      chapter: CH_LEASES,
      expected_marks: "9",
      mastery: 0,
      attempts: 0,
      first_pass: false,
      marks_at_risk: "9",
    },
    {
      chapter: concept(13, "Group audits", 2),
      expected_marks: "7",
      mastery: 0.5,
      attempts: 6,
      first_pass: true,
      marks_at_risk: "3.5",
    },
    {
      chapter: concept(14, "Ethics", 2),
      expected_marks: "5",
      mastery: 0.5,
      attempts: 6,
      first_pass: true,
      marks_at_risk: "2.5",
    },
    {
      chapter: concept(15, "Other", 2),
      expected_marks: "2",
      mastery: 0.5,
      attempts: 6,
      first_pass: true,
      marks_at_risk: "1",
    },
  ],
  mastery_rule: "Mastery is the mean of the latest grades, shrunk by k / (k + 5).",
};

export const mockAnalysis: Schemas["MockAnalysis"] = {
  ...base,
  mock_id: 7,
  document: doc(95, "2025-11"),
  slots: [
    { number: "Q1", marks: "16", scored: "10", seconds: 1800, budget_seconds: 1728 },
    { number: "Q2", marks: "14", scored: "9", seconds: null, budget_seconds: 1512 },
  ],
  chapters: [
    { chapter: CH_AUDIT, marks: "20", scored: "12" },
    { chapter: null, marks: "10", scored: "7" },
  ],
  seconds: 7200,
  minutes_per_mark: 2.4,
  budget_minutes_per_mark: 1.8,
};

export const examLinks: Schemas["ExamLinks"] = {
  ...base,
  item_id: 600,
  links: [
    {
      kind: "asked_in_exam",
      direction: "exam",
      score: 0.8,
      item_id: 502,
      number: "Q3",
      document: doc(91, "2025-05"),
    },
    {
      kind: "repeat_of",
      direction: "exam",
      score: 0.6,
      item_id: 501,
      number: "Q1",
      document: doc(90, "2024-05"),
    },
    {
      kind: "similar",
      direction: "exam",
      score: 0.2,
      item_id: 503,
      number: "Q5",
      document: doc(91, "2025-05"),
    },
  ],
};

export const comments: Schemas["ExaminerComments"] = {
  ...base,
  item_id: 600,
  comments: [
    {
      id: 1,
      attempt: "2025-05",
      paper: 2,
      number: "Q3",
      item_id: 502,
      via_item_id: 502,
      text: "Sample comment: students ignored the scoping of the engagement.",
      topic_phrase: "This question is based on SA 300",
      pages: { document_id: 99, start: 12, end: 12 },
    },
    {
      id: 2,
      attempt: "2024-05",
      paper: 2,
      number: null,
      item_id: null,
      via_item_id: null,
      text: "Sample paper-level comment.",
      topic_phrase: null,
      pages: { document_id: 98, start: 2, end: 2 },
    },
  ],
};

export const never: { n: number; rule_version: number; generated_at: null } = {
  n: 0,
  rule_version: 1,
  generated_at: null,
};
