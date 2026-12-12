import type { Schemas } from "../../api/client";

type Kind = Schemas["ItemSummary"]["kind"];

const KIND_WORDS: Record<Kind, string> = {
  question: "Question",
  mcq: "MCQ",
  illustration: "Illustration",
  case_scenario: "Case scenario",
};

/** A number that already carries its own word or letter prefix: "TYK 27", "MCQ13", "Q13". */
export function isPrefixed(number: string): boolean {
  return /^[A-Za-z]{2,}|^[A-Za-z]\d/.test(number);
}

/**
 * "Question 3", "MCQ 12", but "Illustration 2" or "TYK 27" as printed: numbers that already
 * start with a word (study-material numbering) are not prefixed again.
 */
export function itemLabel(kind: Kind, number: string): string {
  return isPrefixed(number) ? number : `${KIND_WORDS[kind]} ${number}`;
}
