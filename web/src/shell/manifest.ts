/**
 * The navigation manifest as plain data (F0 contract 4, U1 contract C3), importable by Playwright
 * tests. `MANIFEST` lists every route; `routes.ts` pairs each with its lazy page. The header
 * shows the `SECTIONS`, and each route lights up the section it belongs to.
 */
export type RouteOwner = "F0" | "F1" | "F2" | "R1" | "A1";
export type RouteId =
  | "today"
  | "plan"
  | "library"
  | "practice"
  | "mocks"
  | "analysis"
  | "revise"
  | "attention"
  | "settings";

export type SectionId = "today" | "study" | "practice" | "patterns" | "progress" | "account";

export type ManifestEntry = {
  id: RouteId;
  path: string;
  label: string;
  owner: RouteOwner;
  /** The header entry this page belongs to; `account` pages are in the account menu. */
  section: SectionId;
};

export const MANIFEST: readonly ManifestEntry[] = [
  { id: "today", path: "/", label: "Today", owner: "F2", section: "today" },
  { id: "library", path: "/library", label: "Study", owner: "F1", section: "study" },
  { id: "revise", path: "/revise", label: "Summaries", owner: "R1", section: "study" },
  { id: "practice", path: "/practice", label: "Practice", owner: "F1", section: "practice" },
  { id: "mocks", path: "/mocks", label: "Timed papers", owner: "F1", section: "practice" },
  { id: "analysis", path: "/analysis", label: "Progress", owner: "A1", section: "progress" },
  { id: "plan", path: "/plan", label: "Plan", owner: "F2", section: "progress" },
  { id: "settings", path: "/settings", label: "Settings", owner: "F0", section: "account" },
  {
    id: "attention",
    path: "/attention",
    label: "Content problems",
    owner: "F1",
    section: "account",
  },
];

/** The header, in order. Each links to its section's first page. */
export const SECTIONS: readonly { id: SectionId; path: string; label: string }[] = [
  { id: "today", path: "/", label: "Today" },
  { id: "study", path: "/library", label: "Study" },
  { id: "practice", path: "/practice", label: "Practice" },
  { id: "patterns", path: "/analysis/1", label: "Exam patterns" },
  { id: "progress", path: "/analysis", label: "Progress" },
];

/** The manifest entry for a path: `/` only matches exactly, others also match below them. */
export function entryFor(pathname: string): ManifestEntry | undefined {
  return MANIFEST.find((entry) =>
    entry.path === "/"
      ? pathname === "/"
      : pathname === entry.path || pathname.startsWith(`${entry.path}/`),
  );
}

/** The header section a path lights up. The marking tree lives under the plan but is Study;
 * a paper's analysis lives under Progress's address but has its own entry. */
export function sectionFor(pathname: string): SectionId | undefined {
  if (pathname === "/plan/topics") return "study";
  if (/^\/analysis\/\d/.test(pathname)) return "patterns";
  return entryFor(pathname)?.section;
}

/** Pages that answer one question at a time hide the navigation. */
export function isFocusPath(pathname: string): boolean {
  return pathname === "/practice/session" || /^\/mocks\/\d+$/.test(pathname);
}

export const SIGN_IN_PATH = "/sign-in";
export const DESIGN_PATH = "/design";
