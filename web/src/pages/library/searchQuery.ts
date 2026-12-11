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
  IT1961: "Section {n}",
  IT2025: "Section {n}",
  ITR1961: "Rule {n}",
  ITR2025: "Rule {n}",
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
 * "Section 194J". A key of a kind not listed comes back unchanged.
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
