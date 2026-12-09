/** Plain-words labels for source categories and the like. */
const CATEGORY_LABELS: Record<string, string> = {
  rtp: "RTP",
  mtp: "MTP",
  study_material: "Study material",
  past_paper: "Past paper",
};

export function categoryLabel(category: string): string {
  return (
    CATEGORY_LABELS[category] ?? category.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase())
  );
}

export const PAPERS = [1, 2, 3, 4, 5, 6];

export const KIND_LABELS = {
  question: "Question",
  mcq: "MCQ",
  illustration: "Illustration",
  case_scenario: "Case scenario",
} as const;

export const LINK_LABELS = {
  corrigendum: "Corrigendum",
  statutory_update: "Statutory update",
  judicial_update: "Judicial update",
} as const;
