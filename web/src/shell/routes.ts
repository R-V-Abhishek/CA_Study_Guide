/**
 * The manifest (`manifest.ts`) paired with lazy pages. The router and the rail are built from
 * these lists; each page module default-exports its page component.
 *
 * Each entry's `path` is its root: the router also matches everything below it
 * (`/library/*`), so owners nest their own routes inside their page with <Routes>.
 */
import { lazy, type ComponentType, type LazyExoticComponent } from "react";
import { MANIFEST, type ManifestEntry, type RouteId } from "./manifest";

export { DESIGN_PATH, SIGN_IN_PATH } from "./manifest";
export type { ManifestEntry, RouteId, RouteOwner } from "./manifest";

type Page = LazyExoticComponent<ComponentType>;
export type RouteEntry = ManifestEntry & { page: Page };

const PAGES: Record<RouteId, Page> = {
  today: lazy(() => import("../pages/today/TodayPage")),
  plan: lazy(() => import("../pages/plan/PlanPage")),
  library: lazy(() => import("../pages/library/LibraryPage")),
  practice: lazy(() => import("../pages/practice/PracticePage")),
  mocks: lazy(() => import("../pages/mocks/MocksPage")),
  analysis: lazy(() => import("../pages/analysis/AnalysisPage")),
  revise: lazy(() => import("../pages/revise/RevisePage")),
  attention: lazy(() => import("../pages/attention/AttentionPage")),
  settings: lazy(() => import("../pages/settings/SettingsPage")),
};

/** Every manifest entry with its page: what the router registers inside the shell. */
export const ROUTES: readonly RouteEntry[] = MANIFEST.map((entry) => ({
  ...entry,
  page: PAGES[entry.id],
}));
export const RAIL = ROUTES.filter((entry) => entry.place === "main");
export const RAIL_FOOTER = ROUTES.filter((entry) => entry.place === "footer");

/** Outside the shell: the sign-in screen. Unknown paths get the not-found page. */
export const SignInPage = lazy(() => import("../pages/sign-in/SignInPage"));
export const NotFoundPage = lazy(() => import("../pages/not-found/NotFoundPage"));

/** The design-system gallery: dev and test builds only, never in production. */
export const DesignGallery: Page | null =
  import.meta.env.MODE === "production"
    ? null
    : lazy(() => import("../pages/design/DesignGallery"));
