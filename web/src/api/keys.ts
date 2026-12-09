/**
 * Every TanStack Query key is built here (F0 contract 3), so invalidation is greppable.
 * F1 and F2 each add their own section below; keep keys as arrays starting with a resource.
 */
export const keys = {
  // F0: session and settings
  me: () => ["me"] as const,
  settings: () => ["settings"] as const,

  // F1: library, practice, mocks, attention (added in F1)

  // F2: study, calendar, plan (added in F2)
} as const;
