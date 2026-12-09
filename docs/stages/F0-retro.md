# F0 — Shell and design system: retro (2026-12-09)

## Delivered
- **API 1.1.0** (additive; snapshot, client and `API_VERSION` in one commit, `a79938c`):
  - `Me.today`: the owner's day from `get_today` (Asia/Kolkata).
  - `Problem.errors` typed as `FieldError {loc, msg, type}`.
  - Error responses documented as `application/problem+json`. The server already sent that type; `problems.declare_problem_media_type` rewrites FastAPI's generated `application/json` entries.
- **Serving the app (C6):** `castudy/api/web.py`. When `CASTUDY_WEB_DIST` (default `web/dist`) has an `index.html`:
  - `/assets` is served with `public, max-age=31536000, immutable`;
  - root files such as the favicon are served `no-cache`;
  - HTML `GET`s outside `/api` get `index.html` (`no-cache`);
  - unknown `/api/*` paths and non-HTML requests still get the 404 problem;
  - `/api/docs` still works in dev.
- **Dev sign-in fixes:** it uses the request's DB session (new `castudy/api/context.py` holds `get_db` and `get_today`, so `auth` can depend on them) and the same Origin check as every other write.
- **Browser-test server:** `castudy/testing/browser_server.py` starts a disposable `PostgresSandbox`, migrates, seeds `seed_library` and serves `web/dist-test` on loopback. It never reads `.env`, and the container is removed on SIGTERM.
- **`web/`:** one pnpm package (see [web/README.md](../../web/README.md)):
  - **Toolchain:** the S1 pins, TypeScript 5.9.3, and the 14-day release-age guard.
  - **API layer:** the generated client and `api/client.ts`: `ApiProblem` with `fieldErrors()`, CSRF from the cached `/me` with one refetch and retry on `csrf_rejected`, the 401 redirect to `/sign-in?return_to=`, and query defaults. Query keys live in `keys.ts`.
  - **Shared code:** `lib/format` (`6 Dec 2026` from a fixed month table, `en-IN` grouping, `₹` plus a no-break space), `lib/theme` and `lib/links` (`sourcePageHref`).
  - **Navigation:** the route manifest, split into plain data (`shell/manifest.ts`, which Playwright imports for counts) and lazy pages (`shell/routes.ts`).
- **Design system (lane A):**
  - 36 component exports with frozen props in `ui/index.ts`.
  - The ledger tokens. Tailwind's default palette, fonts and shadows are removed, so only tokens exist.
  - Plex Sans variable, subset to Latin plus ₹ (90 KB woff2). Plex Serif latin, plus latin-ext loaded only for ₹.
  - The margin as a CSS subgrid column with one full-height red rule.
  - The `/design` gallery (dev and test builds only) with neutral sample content and Temml-rendered formulas.
- **Shell and session (lane B):**
  - **Shell:** the rail from the manifest, with skip link, focus on `#main` per navigation, error boundaries and sign out.
  - **Sign-in:** Auth0 link carrying a validated `return_to`. The dev sign-in button exists only in dev and test builds.
  - **Settings:** every field, field errors from a 422, the B4 capacity note and a per-browser theme control.
  - **Other pages:** not-found, and stubs for every F1, F2 and R1 entry.
- **Lint rules:**
  - pages and the shell can't use raw colours or fonts;
  - `data-testid` is refused;
  - only `api/client.ts` may import `openapi-fetch`.
- **Check scripts:** `check:api` (client freshness plus a guard against hand-written API shapes) and `check:size` (initial JS budget).
- **CI:** a `frontend` job next to `backend`: install from the lockfile, `check:api`, Prettier, ESLint, `tsc`, Vitest, build, size, test build, then Playwright on Chromium and WebKit.
- **Build:** L0 serial (`a79938c`, `83a1bc8`), then lanes A and B in parallel worktrees on Sonnet. Merged A then B, with every check after each merge, then one integration fix commit (`b786eda`).

## Exit criteria — evidence
| # | Criterion | Result |
|---|---|---|
| 1 | All checks green | Local, after the final commit: ruff and ruff format clean, strict mypy clean, **pytest 494 passed**; `pnpm format:check`, `lint`, `type-check`, `check:api` clean; **Vitest 54 passed** (6 files); **Playwright 76 passed** (38 per browser, Chromium and WebKit, 1.6 min); build and test build. CI on `v2`: L0 run 48226958549 green (backend and frontend); integrated run 48235529278 on `b786eda` green (backend and frontend; Playwright 76 passed in 1.9 min on ubuntu). |
| 2 | Contract | The snapshot test passes at 1.1.0 (plus new tests for `FieldError`, the problem+json declarations, and a field error landing on `["body","hours_per_week"]`). `pnpm check:api`: "api client fresh; 69 schema names, no hand-written shapes". |
| 3 | Real sign-in | **Done by the owner on 2026-12-09:** Google sign-in through Auth0 on `caf2 serve` against the dev DB. Checked read-only: a new `auth_session` row on account 5 (`google-oauth2`), created 16:07 UTC. Sign-out revocation was not yet observed (the session was still live when checked); the revocation path is covered by `session.spec`. |
| 4 | Session edges | `session.spec` on the disposable DB, in both browsers: a signed-out deep link goes to sign-in and back; an invalid `return_to` falls back to `/`; an expired session (cookies cleared mid-use) goes to sign-in with `return_to=/settings` and back; a CSRF refusal (session rotated under the app) gives exactly one extra `GET /api/me` and two `PUT /api/settings`, and the save succeeds; a 500 shows ProblemMessage, and "Try again" recovers; sign out leads to `/api/me` 401. |
| 5 | Settings | `settings.spec`: the round trip survives a reload; a 422 (hours 0) appears only on the Hours field with `aria-invalid`; the capacity note shows. **Real data (owner, 2026-12-09):** exam date 3 May 2027, 50 h a week, 40 min a topic, all 6 papers, saved on account 5. |
| 6 | Shell and routes | `routes.spec`: every manifest entry renders its h1, and visited equals `MANIFEST.length` (8) and is more than 0; the rail link count equals the manifest; the unknown path shows "Page not found" inside the shell; `/api/nope` gives a 404 problem+json. Backend `test_web.py` covers the same rules server-side (18 tests). |
| 7 | Design system | The Vitest count test shows 36 gallery sections, equal to the 36 component exports, and more than 0. axe finds 0 serious or critical violations on the gallery, Today and Settings, light and dark, in both browsers. Keyboard: the rail and skip link, Settings filled and saved by keyboard, a dialog opened with Enter (focus inside, Escape closes, focus returns). Reduced motion gives a 0s transition. 375 px: no horizontal scroll on the gallery, Today and Settings. Margin cells share one column on the gallery, Today and Settings (`layout.spec`, added at integration). |
| 8 | Look | **Accepted by the owner on 2026-12-09.** Screenshots in `data/spikes/F0/build-shots/` (ignored): sign-in, Today, Settings and Settings with a field error, light and dark; Settings at 375 px; the gallery full page in light, dark and 375 px. Made with `web/scripts/shots.mjs`. Checked against the principles: no all-caps labels, and red only for the margin rule, field errors and "may be outdated". |
| 9 | Speed | Production build: **112.8 KB gzip initial JS** (budget 250); every page and the gallery are lazy, and the production build contains no gallery, Temml or dev sign-in. Measured on the disposable server with the same app, warm, because signing a script into the dev DB would create an account there (the B4 lesson): the shell is interactive (rail plus h1) in **853–871 ms**; first-load API calls are 1 on Today (`/api/me`) and 2 on Settings (`/api/me`, `/api/settings`). |
| 10 | No side effects | Browser tests and screenshots used only disposable databases; no `castudy.disposable` container was left running. Dev DB counts before and after all runs (`data/spikes/F0/devdb-*.txt`) are equal except `login_transaction` 4 → 5. That row is from the integrator's deliberate `GET /api/auth/login` probe while preparing exit 3; it is unused and expires. |
| 11 | Retro | This file and the README row. |

## Measured numbers
- **CI (S4, ubuntu-24.04):** browser server ready in 11.0 s (including the first postgres pull), Playwright on Chromium and WebKit 24 s for the L0 smoke tests, frontend job 1 min 49 s. Well under the 60 s target, so the U6 fallback (Chromium only in CI) isn't needed.
- **Local (macOS):** server ready in 1.3–1.5 s; the full browser suite of 76 tests takes 1.6 min.
- **Generated client:** 41 operations and 69 schemas (3,482 lines), generated in under 0.1 s.
- **Lanes:** A took about 15 min and 55 tool calls; B about 9 min and 26.

## Surprises
- **uvicorn re-raises SIGTERM** after its graceful shutdown. The default handler then killed the browser server before `PostgresSandbox.__exit__`, which leaked the container. Fixed with a SIGTERM handler that raises `SystemExit`, and checked manually and through Playwright.
- **`api_settings` read the developer's `.env`.** The real OIDC issuer has been in `.env` since the owner's sign-in, so `test_login_unconfigured` got a 302. Tests now pass `_env_file=None` (B4 was green because CI has no `.env`).
- **ICU abbreviates September as "Sept"** in `en-IN` and `en-GB`, and engines differ, so `lib/format` uses a fixed month table.
- **Node's `Request` (under jsdom) rejects relative URLs.** The client uses `window.location.origin` as its base, which is still same-origin.
- **A plain wrapper breaks the margin subgrid.** Settings wrapped its panels in a `<form>` and a `<div>`, so the panel surface sat 80 px off its content. Each lane passed its own tests, and only the integrated screenshot showed it. Fixed (the form is a `margin-grid`), and `layout.spec` now checks real pages. The rule (rows must be direct children of a Page, Panel, Tree or `margin-grid`) is in `Layout.tsx` and `components.css`.
- **The sign-in card nested a Page margin grid,** which pushed its content off-centre. Fixed at integration.
- **A laptop sleep mid-run** made one browser run report 5 failures with 9–15 minute durations. The rerun passed 76/76. Read durations past the 30 s test timeout as a suspended process, not as flakiness.
- **Lane B deviations, accepted:**
  - The production-bundle check looks for the "Dev sign-in" text, because the frozen client names the `dev-login` path.
  - The dev sign-in sends the default subject and name, since `DevLoginIn`'s fields are required in the generated type.
  - The WebKit rail keyboard test uses Alt+Tab, because Safari skips links on Tab by default.

## Contract changes during the stage
- **API:** 1.1.0 exactly as planned (C5). No other API change.
- **C4 manifest:** split into `shell/manifest.ts` (data: id, path, label, icon, owner, place) and `shell/routes.ts` (lazy pages) before the lanes started, so Playwright can assert counts against the manifest.
- **C7 additions in L0:**
  - `ButtonLink` (an Auth0 link styled as a button), `Icon`, `Page`, `Panel`, `MarginRow`, `Tree` and `SheetBlock` were added to the planned list.
  - `lib/links.sourcePageHref(documentId, page)` freezes F1's source-page route: `/library/documents/:id/pages/:page`.
- **Lane A token additions:** `--margin-gap`, `--main-pad` and `--input-border` (a 3:1 field border). No approved value changed.
- **The browser-test port** is set by `CASTUDY_BROWSER_PORT` (default 8765), so lanes can run in parallel.

## Open items and inputs for the next stages
- **Exit 3 (owner): done 2026-12-09.** The steps were: start Colima and the dev DB (`colima start`, `docker compose up -d db`), then build and serve (`cd web && pnpm build && cd .. && uv run caf2 serve`). Open `http://localhost:8000/settings` signed out, sign in with Google, and check:
  - you land back on `/settings`;
  - the rail shows your name;
  - Today shows the date in its margin;
  - Sign out revokes the session (`auth_session.revoked_at` set, `account_id` 5).

  Then save your real settings (exit 5 on real data).
- **F1 and F2:**
  - Code against `docs/api/openapi.json` 1.1.0 and the components in `ui/index.ts`.
  - Add query keys in your own section of `api/keys.ts`.
  - Nest your routes under your manifest entry.
  - Keep margin rows direct children of a Page, Panel, Tree or `margin-grid`.
  - F1 implements `/library/documents/:id/pages/:page`.
- **Housekeeping:** the lane worktrees `/Users/rva/Projects/ca-study-2-wt/f0-lane-{a,b}` and branches `f0-lane-a`, `f0-lane-b` are merged and await the owner's OK to delete.
- **Unchanged carry-ins from B4:** the `authlib.jose` deprecation warning still prints; `joserfc` remains a later change.

## Lessons
- **Freezing props and markup class names in L0 let two lanes merge with zero conflicts.** The one cross-lane bug came from a layout rule (the subgrid chain) that a props contract can't express. Next time, write such rules as a test in L0.
- **The integrated screenshot found what 130 lane tests didn't.** Keep "integrator looks at the shots" as a step, not just "owner reviews".
- **Cleanup belongs on every exit path:** check for leaked containers after each run, not only on success.
