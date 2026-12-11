/** The app shell: providers, router, rail, session handling (lane B). */
import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import { Suspense, useEffect, useRef, useState } from "react";
import {
  createBrowserRouter,
  Navigate,
  NavLink,
  Outlet,
  RouterProvider,
  useLocation,
  useNavigate,
  type RouteObject,
} from "react-router";
import {
  ApiProblem,
  api,
  meQuery,
  queryClient,
  setSessionExpiredHandler,
  signInPath,
  unwrap,
} from "../api/client";
import { Icon, ProblemMessage, Skeleton, ToastProvider, useToast } from "../ui";
import { ErrorBoundary, RouteError } from "./ErrorBoundary";
import {
  DESIGN_PATH,
  DesignGallery,
  NotFoundPage,
  RAIL,
  RAIL_FOOTER,
  ROUTES,
  SIGN_IN_PATH,
  SignInPage,
} from "./routes";

const SITE = "CA Final study";

/** The manifest entry for a path: `/` only matches exactly, others also match below them. */
export function titleFor(pathname: string): string {
  const entry = ROUTES.find((route) =>
    route.path === "/"
      ? pathname === "/"
      : pathname === route.path || pathname.startsWith(`${route.path}/`),
  );
  return `${entry?.label ?? "Page not found"} — ${SITE}`;
}

/** On every navigation inside the shell: set the document title and move focus to the page. */
function useNavigationEffects(): void {
  const { pathname } = useLocation();
  const first = useRef(true);
  useEffect(() => {
    document.title = titleFor(pathname);
    if (first.current) {
      first.current = false;
      return;
    }
    document.getElementById("main")?.focus();
  }, [pathname]);
}

function SignOutButton() {
  const navigate = useNavigate();
  const toast = useToast();
  const signOut = async () => {
    try {
      await unwrap(api.POST("/api/auth/logout"));
    } catch {
      toast.show({ message: "Could not sign out. Try again.", tone: "error" });
      return;
    }
    queryClient.clear();
    await navigate(SIGN_IN_PATH, { replace: true });
  };
  return (
    <button type="button" className="rail-action" onClick={() => void signOut()}>
      Sign out
    </button>
  );
}

/**
 * The rail. Below 900 px it collapses to a bar with the site name and a Menu button that
 * shows the same links as a disclosure (F12 polish P4); it closes on navigation and on Escape.
 */
function Rail() {
  const location = useLocation();
  // Open only on the page where it was opened: any navigation closes it, with no effect.
  const [openAt, setOpenAt] = useState<string | null>(null);
  const open = openAt === location.pathname;
  const toggle = useRef<HTMLButtonElement>(null);
  // Escape closes it wherever focus is (WebKit doesn't focus a clicked button).
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpenAt(null);
      toggle.current?.focus();
    };
    document.addEventListener("keydown", onKeyDown);
    return () => document.removeEventListener("keydown", onKeyDown);
  }, [open]);
  return (
    <nav className="rail" aria-label="Main" data-open={open}>
      <div className="rail-bar">
        <span className="rail-brand">{SITE}</span>
        <button
          ref={toggle}
          type="button"
          className="rail-menu"
          aria-expanded={open}
          aria-controls="rail-links"
          onClick={() => setOpenAt(open ? null : location.pathname)}
        >
          {open ? "Close menu" : "Menu"}
        </button>
      </div>
      <div className="rail-links" id="rail-links">
        {RAIL.map((entry) => (
          <NavLink key={entry.path} to={entry.path} end={entry.path === "/"}>
            <Icon name={entry.icon} /> {entry.label}
          </NavLink>
        ))}
        <span className="rail-spacer"></span>
        {RAIL_FOOTER.map((entry) => (
          <NavLink key={entry.path} to={entry.path}>
            <Icon name={entry.icon} /> {entry.label}
          </NavLink>
        ))}
        <SignOutButton />
      </div>
    </nav>
  );
}

function Shell() {
  const me = useQuery(meQuery);
  const location = useLocation();
  useNavigationEffects();
  if (me.isError && me.error instanceof ApiProblem && me.error.status === 401) {
    return <Navigate to={signInPath(location.pathname + location.search)} replace />;
  }
  if (me.isPending) return <Skeleton label="Loading" />;
  if (me.isError) return <ProblemMessage error={me.error} onRetry={() => void me.refetch()} />;
  return (
    <>
      <a className="skip-link" href="#main">
        Skip to content
      </a>
      <div className="app">
        <Rail />
        <main className="main" id="main" tabIndex={-1}>
          <ErrorBoundary resetKey={location.pathname}>
            <Suspense fallback={<Skeleton label="Loading page" />}>
              <Outlet />
            </Suspense>
          </ErrorBoundary>
        </main>
      </div>
    </>
  );
}

const shellRoutes: RouteObject[] = ROUTES.map(({ path, page: Page }) =>
  path === "/"
    ? { index: true, element: <Page /> }
    : { path: `${path.slice(1)}/*`, element: <Page /> },
);

const routes: RouteObject[] = [
  { path: SIGN_IN_PATH, element: <SignInPage />, errorElement: <RouteError /> },
  ...(DesignGallery ? [{ path: DESIGN_PATH, element: <DesignGallery /> }] : []),
  {
    path: "/",
    element: <Shell />,
    errorElement: <RouteError />,
    children: [...shellRoutes, { path: "*", element: <NotFoundPage /> }],
  },
];

const router = createBrowserRouter(routes);

setSessionExpiredHandler((returnTo) => {
  void router.navigate(signInPath(returnTo), { replace: true });
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <ToastProvider>
        <Suspense fallback={<Skeleton label="Loading" />}>
          <RouterProvider router={router} />
        </Suspense>
      </ToastProvider>
    </QueryClientProvider>
  );
}
