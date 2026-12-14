/**
 * Every TanStack Query key is built here (F0 contract 3), so invalidation is greppable.
 * F1 and F2 each add their own section below; keep keys as arrays starting with a resource.
 */
export const keys = {
  // F0: session and settings
  me: () => ["me"] as const,
  settings: () => ["settings"] as const,

  // F1: library, practice, mocks, attention (frozen in F1/F2 L0)
  papers: () => ["papers"] as const,
  conceptTree: (paper: number) => ["concepts", "tree", paper] as const,
  concept: (id: number) => ["concepts", id] as const,
  documents: (filters: Readonly<Record<string, string | number | boolean | undefined>>) =>
    ["documents", "list", filters] as const,
  document: (id: number) => ["documents", id] as const,
  items: (filters: Readonly<Record<string, string | number | boolean | undefined>>) =>
    ["items", "list", filters] as const,
  item: (id: number) => ["items", id] as const,
  notes: (filters: Readonly<{ item?: number; concept?: number }>) => ["notes", filters] as const,
  search: (q: string, paper?: number) => ["search", q, paper ?? null] as const,
  practiceNext: (params: Readonly<Record<string, string | number | boolean | undefined>>) =>
    ["practice", "next", params] as const,
  weakAreas: (paper?: number) => ["weak-areas", paper ?? null] as const,
  mocks: (finished?: boolean) => ["mocks", "list", finished ?? null] as const,
  mock: (id: number) => ["mocks", id] as const,
  attention: (filters: Readonly<Record<string, string | number | undefined>>) =>
    ["attention", filters] as const,
  status: () => ["status"] as const,

  // F2: study, calendar, plan (frozen in F1/F2 L0); days are ISO dates
  calendar: (from: string, to: string) => ["calendar", from, to] as const,
  plan: (from: string, to: string) => ["plan", from, to] as const,
  progress: () => ["progress"] as const,
  revisionQueue: () => ["revision-queue"] as const,

  // A1: exam analysis (lane E). Each paper's views share the ["analysis", "paper", n] prefix.
  analysisSlots: (paper: number) => ["analysis", "paper", paper, "slots"] as const,
  analysisChapters: (paper: number) => ["analysis", "paper", paper, "chapters"] as const,
  analysisProvisions: (paper: number) => ["analysis", "paper", paper, "provisions"] as const,
  analysisOverlap: (paper: number) => ["analysis", "paper", paper, "overlap"] as const,
  analysisComments: (paper: number, chapter: number | null) =>
    ["analysis", "paper", paper, "comments", chapter] as const,
  analysisRisk: () => ["analysis", "risk"] as const,
  analysisMock: (id: number) => ["analysis", "mock", id] as const,
  examLinks: (item: number) => ["analysis", "item", item, "links"] as const,
  examinerComments: (item: number) => ["analysis", "item", item, "comments"] as const,

  // R1: revision sheets (lane C)
  sheets: (paper: number | null) => ["sheets", "list", paper] as const,
  sheet: (id: number) => ["sheets", id] as const,
} as const;

/**
 * What each kind of write makes stale (F1/F2 contract 2). Invalidate with
 * `invalidate(STALE_AFTER.study)` (from `client.ts`) after the write succeeds; prefixes match every key below them.
 */
export const STALE_AFTER = {
  /** A mark, unmark, plan move or applied draft. */
  study: [
    ["calendar"],
    ["plan"],
    ["progress"],
    ["revision-queue"],
    ["concepts"],
    ["analysis", "risk"],
  ],
  /** A practice attempt or a mock answer or finish. */
  attempt: [["weak-areas"], ["practice"], ["items"], ["mocks"], ["analysis", "risk"]],
  /** A manual tag, a flag raised or resolved, or a note. */
  content: [["attention"], ["items"], ["status"], ["concepts"], ["notes"]],
} as const satisfies Record<string, readonly (readonly string[])[]>;
