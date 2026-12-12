/**
 * What goes to `/api/search`. A bare section number such as `194J` or `115BAA` names no kind of
 * citation on its own (the API reads "section 194J"), so it is sent as a section.
 */
export function apiQuery(raw: string): string {
  const text = raw.trim();
  return /^\d{1,4}[A-Za-z]{0,4}(\(\w+\))*$/.test(text) ? `section ${text}` : text;
}

const STANDARDS: Readonly<Record<string, string>> = {
  INDAS: "Ind AS",
  AS: "AS",
  SA: "SA",
  SQC: "SQC",
  SQM: "SQM",
  SRE: "SRE",
  SAE: "SAE",
  SRS: "SRS",
};

/** Where `{n}` is the section or rule number. */
const SECTIONS: Readonly<Record<string, string>> = {
  IT1961: "Section {n}, Income-tax Act 1961",
  IT2025: "Section {n}, Income-tax Act 2025",
  ITR1961: "Rule {n}, Income-tax Rules 1962",
  ITR2025: "Rule {n}, Income-tax Rules under the 2025 Act",
  GST: "Section {n}, CGST Act",
  IGST: "Section {n}, IGST Act",
  GSTR: "Rule {n}, CGST Rules",
  CUS: "Section {n}, Customs Act",
  CTA: "Section {n}, Customs Tariff Act",
  CA2013: "Section {n}, Companies Act",
};

const STATUTES: Readonly<Record<string, string>> = {
  FEMA: "FEMA",
  SEBI: "SEBI Act",
  IBC: "IBC",
  CA2013: "Companies Act",
  GST: "GST law",
  CUS: "Customs Act",
};

/**
 * A citation key as a student prints it: `INDAS:115` is "Ind AS 115", `IT1961:194J` is
 * "Section 194J, Income-tax Act 1961". A key of a kind not listed comes back unchanged.
 */
export function printedKey(key: string): string {
  const at = key.indexOf(":");
  if (at < 0) return key;
  const kind = key.slice(0, at);
  const value = key.slice(at + 1);
  if (kind === "ACT") return STATUTES[value] ?? key;
  const standard = STANDARDS[kind];
  if (standard !== undefined) return `${standard} ${value}`;
  const section = SECTIONS[kind];
  return section !== undefined ? section.replace("{n}", value) : key;
}

/**
 * The citations a search actually found, as printed and without repeats. A bare "194J" is
 * tried against every Act a paper defaults to; only the keys some result matched are shown
 * (all the query's keys when only concepts were found).
 */
export function matchedCitations(result: {
  keys: readonly string[];
  items: readonly { matched_keys: readonly string[] }[];
}): string[] {
  const matched = result.items.flatMap((hit) => hit.matched_keys);
  const keys =
    matched.length > 0 ? result.keys.filter((key) => matched.includes(key)) : result.keys;
  return [...new Set(keys.map(printedKey))];
}
