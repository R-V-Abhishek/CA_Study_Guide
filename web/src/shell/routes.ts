/**
 * The navigation manifest (F0 contract 4). The router and the rail are built from it, and the
 * browser tests visit every entry. Each page module default-exports its page component.
 *
 * - `path` is the entry's root; the router also matches everything below it (`/library/*`),
 *   so owners nest their own routes inside their page with <Routes>.
 * - `owner` says which stage fills the page; F0 ships a stub for every entry it doesn't own.
 * - Settings is F0's first real page. Sign out is a rail action, not a route.
 */
import { lazy, type ComponentType, type LazyExoticComponent } from "react";
import type { IconName } from "../ui";

export type RouteOwner = "F0" | "F1" | "F2" | "R1";

export type RouteEntry = {
  path: string;
  label: string;
  icon: IconName;
  owner: RouteOwner;
  page: LazyExoticComponent<ComponentType>;
};

/** The rail's main list, in order. */
export const RAIL: readonly RouteEntry[] = [
  {
    path: "/",
    label: "Today",
    icon: "today",
    owner: "F2",
    page: lazy(() => import("../pages/today/TodayPage")),
  },
  {
    path: "/plan",
    label: "Plan",
    icon: "plan",
    owner: "F2",
    page: lazy(() => import("../pages/plan/PlanPage")),
  },
  {
    path: "/library",
    label: "Library",
    icon: "library",
    owner: "F1",
    page: lazy(() => import("../pages/library/LibraryPage")),
  },
  {
    path: "/practice",
    label: "Practice",
    icon: "practice",
    owner: "F1",
    page: lazy(() => import("../pages/practice/PracticePage")),
  },
  {
    path: "/mocks",
    label: "Mocks",
    icon: "mocks",
    owner: "F1",
    page: lazy(() => import("../pages/mocks/MocksPage")),
  },
  {
    path: "/revise",
    label: "Revise",
    icon: "revise",
    owner: "R1",
    page: lazy(() => import("../pages/revise/RevisePage")),
  },
  {
    path: "/attention",
    label: "Attention",
    icon: "attention",
    owner: "F1",
    page: lazy(() => import("../pages/attention/AttentionPage")),
  },
];

/** The rail's lower list (above Sign out). */
export const RAIL_FOOTER: readonly RouteEntry[] = [
  {
    path: "/settings",
    label: "Settings",
    icon: "settings",
    owner: "F0",
    page: lazy(() => import("../pages/settings/SettingsPage")),
  },
];

/** Every manifest entry: what the router registers inside the shell and the tests visit. */
export const ROUTES: readonly RouteEntry[] = [...RAIL, ...RAIL_FOOTER];

/** Outside the shell: the sign-in screen. Unknown paths get the not-found page. */
export const SIGN_IN_PATH = "/sign-in";
export const SignInPage = lazy(() => import("../pages/sign-in/SignInPage"));
export const NotFoundPage = lazy(() => import("../pages/not-found/NotFoundPage"));

/** The design-system gallery: dev and test builds only, never in production. */
export const DESIGN_PATH = "/design";
export const DesignGallery: LazyExoticComponent<ComponentType> | null =
  import.meta.env.MODE === "production"
    ? null
    : lazy(() => import("../pages/design/DesignGallery"));
