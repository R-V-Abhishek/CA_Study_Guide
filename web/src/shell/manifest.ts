/**
 * The navigation manifest as plain data (F0 contract 4), importable by Playwright tests.
 * `routes.ts` pairs each entry with its lazy page; the rail and the router are built from it.
 * Settings is F0's first real page. Sign out is a rail action, not a route.
 */
import type { IconName } from "../ui/Icon";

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

export type ManifestEntry = {
  id: RouteId;
  path: string;
  label: string;
  icon: IconName;
  owner: RouteOwner;
  /** main: the rail's list; footer: the rail's lower list, above Sign out. */
  place: "main" | "footer";
};

export const MANIFEST: readonly ManifestEntry[] = [
  { id: "today", path: "/", label: "Today", icon: "today", owner: "F2", place: "main" },
  { id: "plan", path: "/plan", label: "Plan", icon: "plan", owner: "F2", place: "main" },
  {
    id: "library",
    path: "/library",
    label: "Library",
    icon: "library",
    owner: "F1",
    place: "main",
  },
  {
    id: "practice",
    path: "/practice",
    label: "Practice",
    icon: "practice",
    owner: "F1",
    place: "main",
  },
  { id: "mocks", path: "/mocks", label: "Mocks", icon: "mocks", owner: "F1", place: "main" },
  {
    id: "analysis",
    path: "/analysis",
    label: "Analysis",
    icon: "analysis",
    owner: "A1",
    place: "main",
  },
  { id: "revise", path: "/revise", label: "Revise", icon: "revise", owner: "R1", place: "main" },
  {
    id: "attention",
    path: "/attention",
    label: "Attention",
    icon: "attention",
    owner: "F1",
    place: "main",
  },
  {
    id: "settings",
    path: "/settings",
    label: "Settings",
    icon: "settings",
    owner: "F0",
    place: "footer",
  },
];

export const SIGN_IN_PATH = "/sign-in";
export const DESIGN_PATH = "/design";
