/** The app shell: providers, router, rail (L0 minimal version; lane B owns this directory). */
import { QueryClientProvider, useQuery } from "@tanstack/react-query";
import { Suspense } from "react";
import {
  createBrowserRouter,
  NavLink,
  Outlet,
  RouterProvider,
  type RouteObject,
} from "react-router";
import { meQuery, queryClient } from "../api/client";
import { ProblemMessage, Skeleton, ToastProvider } from "../ui";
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

function Shell() {
  const me = useQuery(meQuery);
  if (me.isPending) return <Skeleton label="Loading" />;
  if (me.isError) return <ProblemMessage error={me.error} onRetry={() => void me.refetch()} />;
  return (
    <div className="app">
      <nav className="rail" aria-label="Main">
        {RAIL.map((entry) => (
          <NavLink key={entry.path} to={entry.path} end={entry.path === "/"}>
            {entry.label}
          </NavLink>
        ))}
        {RAIL_FOOTER.map((entry) => (
          <NavLink key={entry.path} to={entry.path}>
            {entry.label}
          </NavLink>
        ))}
      </nav>
      <main>
        <Suspense fallback={<Skeleton label="Loading page" />}>
          <Outlet />
        </Suspense>
      </main>
    </div>
  );
}

const shellRoutes: RouteObject[] = ROUTES.map(({ path, page: Page }) =>
  path === "/"
    ? { index: true, element: <Page /> }
    : { path: `${path.slice(1)}/*`, element: <Page /> },
);

const routes: RouteObject[] = [
  { path: SIGN_IN_PATH, element: <SignInPage /> },
  ...(DesignGallery ? [{ path: DESIGN_PATH, element: <DesignGallery /> }] : []),
  {
    path: "/",
    element: <Shell />,
    children: [...shellRoutes, { path: "*", element: <NotFoundPage /> }],
  },
];

const router = createBrowserRouter(routes);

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
