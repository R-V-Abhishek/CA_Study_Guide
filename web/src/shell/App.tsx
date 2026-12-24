/** The app shell: providers, router, rail, session handling (lane B). */
import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import { Suspense, useEffect, useRef, useState } from "react";
import {
  createBrowserRouter,
  Link,
  Navigate,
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
  ROUTES,
  SIGN_IN_PATH,
  SignInPage,
} from "./routes";
import { entryFor, isFocusPath, MANIFEST, SECTIONS, sectionFor } from "./manifest";

const SITE = "CA Final study";

export function titleFor(pathname: string): string {
  return `${entryFor(pathname)?.label ?? "Page not found"} — ${SITE}`;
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
    const main = document.getElementById("main");
    // A page that focused its own field (Search) keeps it.
    if (!main?.contains(document.activeElement)) main?.focus();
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
    <button type="button" onClick={() => void signOut()}>
      Sign out
    </button>
  );
}

/** Settings, the content checks and Sign out: a disclosure that closes on navigation and Escape. */
function AccountMenu() {
  const location = useLocation();
  // Open only on the page where it was opened: any navigation closes it, with no effect.
  const [openAt, setOpenAt] = useState<string | null>(null);
  const open = openAt === location.pathname;
  const toggle = useRef<HTMLButtonElement>(null);
  const box = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key !== "Escape") return;
      setOpenAt(null);
      toggle.current?.focus();
    };
    const onPointerDown = (event: PointerEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpenAt(null);
    };
    document.addEventListener("keydown", onKeyDown);
    document.addEventListener("pointerdown", onPointerDown);
    return () => {
      document.removeEventListener("keydown", onKeyDown);
      document.removeEventListener("pointerdown", onPointerDown);
    };
  }, [open]);
  const current = entryFor(location.pathname);
  return (
    <div className="account" ref={box}>
      <button
        ref={toggle}
        type="button"
        className="account-toggle"
        aria-label="Account"
        aria-expanded={open}
        aria-controls="account-menu"
        onClick={() => setOpenAt(open ? null : location.pathname)}
      >
        <Icon name="account" />
      </button>
      <nav id="account-menu" className="account-menu" aria-label="Account" hidden={!open}>
        {MANIFEST.filter((entry) => entry.section === "account").map((entry) => (
          <Link
            key={entry.path}
            to={entry.path}
            aria-current={current === entry ? "page" : undefined}
          >
            {entry.label}
          </Link>
        ))}
        <SignOutButton />
      </nav>
    </div>
  );
}

/** The header: four sections, search and the account menu. A question page shows only a way back. */
function TopBar() {
  const { pathname } = useLocation();
  if (isFocusPath(pathname)) {
    const back = entryFor(pathname)!;
    return (
      <header className="topbar">
        <Link to={back.path}>Back to {back.label}</Link>
      </header>
    );
  }
  const section = sectionFor(pathname);
  return (
    <header className="topbar">
      <nav className="topbar-nav" aria-label="Main">
        {SECTIONS.map((entry) => (
          <Link
            key={entry.id}
            to={entry.path}
            aria-current={entry.id === section ? "page" : undefined}
          >
            {entry.label}
          </Link>
        ))}
      </nav>
      <div className="topbar-tools">
        <Link to="/library/search" aria-label="Search">
          <Icon name="search" />
        </Link>
        <AccountMenu />
      </div>
    </header>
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
        <TopBar />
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
