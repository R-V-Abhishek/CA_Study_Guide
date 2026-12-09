# F0 — Shell and design system: detailed stage plan

Status: **built 2026-12-09; see [F0-retro](F0-retro.md) (exit 3 pending the owner).** Approved by the owner on 2026-12-09. Decisions F0-1 to F0-5 were taken on 2026-12-08. Spikes S1–S5 have run (see Spike results). The owner reviewed the S5 screenshots ("keep it that way"), which confirms F0-1, and completed the S3 real sign-in. **Next: build, starting with L0. See "Build session handoff" below.**

Inputs:
- [B4 retro](B4-retro.md): the frozen API (OpenAPI 1.0.0, 41 operations), the auth model, the production inputs for D1, and the known gaps
- the B0–B3 retros, for process lessons (see "Lessons carried in")
- [docs/2.0-plan.md](../2.0-plan.md):
  - F0 is the shell and design system: app layout, navigation, theme, generated API client and sign-in
  - stack: one React/Vite/Tailwind/TanStack Query app
  - laptop-first
  - reuse v1's OpenAPI client generation and theme package
- v1's web workspace (read only): `web/packages/api-client` (openapi-typescript + openapi-fetch), `web/packages/workspace` (the "ledger" tokens, `AuthGate`, `Dialog`, theme), `playwright.config.ts`

## Build session handoff (read first when starting the build)
**Where things stand (2026-12-09):** plan approved, nothing in `web/` yet, branch `v2`. The docs commits from the planning session are local; push them with the first build commit.

**Reuse from the spikes (all in `data/spikes/F0/`, ignored, on this machine only):**
- **`s1-app/`:** a working scaffold: `package.json`, `pnpm-lock.yaml`, `pnpm-workspace.yaml` (age guard), `tsconfig.json`, `vite.config.ts` (`/api` proxy), `eslint.config.js` (typescript-eslint type-checked plus react-hooks), `playwright.config.ts`, a Vitest example and the axe screenshot script (`s5-shots.mjs`). Copy the configs into `web/` and keep the S1 pins. Don't copy `node_modules`, `dist` or `formulas.mjs` paths.
- **`s3_server.py`:** a prototype of both the browser-test server (`PostgresSandbox`, then `upgrade`, then `seed_library`, then `create_app`; ready in 2.5 s) and the C6 app fallback. L0 turns the first into `web/tests/browser` global setup and the second into `create_app` code with tests.
- **`s5/template.html`:** the approved look. Lift its CSS (light and dark tokens, rail, margin, panel, tree, double-ruled fractions, reader split, form fields, sheet blocks) into `web/src/styles/` and the `ui/` components. **Don't copy its AFM text, page image or page references into the repo.**
- `s5/shots/`: the reference screenshots the owner approved.

**Gotchas met during planning:**
- TypeScript **5.9.3**, not 7: TypeScript 7 has no JS compiler API, so openapi-typescript and typescript-eslint break.
- pnpm's `minimumReleaseAge: 20160` holds versions back to ones at least 14 days old. Don't bypass it to get a newer release.
- **Vite binds `127.0.0.1`,** an exception to the general "dev servers on 0.0.0.0" preference, because the dev sign-in trusts loopback (C6). `caf2 serve` stays as it is.
- Colima is usually stopped. Start it with `colima start` (no resize or reset), and stop it at the end if it was stopped. v1's dev DB container starts with it; leave it alone.
- Browser tests and spikes use `PostgresSandbox` only. The dev DB is read-only evidence (exit 10).
- The real sign-in (exit 3) is the owner's step. Agents never handle credentials.
- The S4 CI timing (ubuntu, WebKit) is still unmeasured. Record it from L0's first CI run, and use the U6 fallback if it's slow.
- Shell aliases: `cp`, `mv` and `rm` prompt, so use `command cp`. `cat` is bat and `ls` is eza.

**Build order:**
1. **L0 (integrator, serial):**
   - API 1.1.0 (C5: `Me.today`, `FieldError`, problem+json), with the snapshot and client regenerated in one commit
   - the C6 serving code and its tests, including the immutable cache header
   - the dev sign-in fixes: request session and Origin check
   - the `web/` scaffold, `api/client.ts` and `keys.ts`, tokens, the `ui/index.ts` props, `routes.ts`, the browser-test server and the CI `frontend` job
2. **Lanes A and B** (Sonnet, separate worktrees), merged A then B with every check after each merge.
3. **Exit criteria 1–11:** the owner does exit 3 and reviews exit 8.

## Where the project stands
| Stage | Delivered | Evidence |
|---|---|---|
| B1–B3 | 12,010 published items with source pages; 1,502 concepts; 9,589 tagged, 2,421 leftover | B1–B3 retros |
| B4 | FastAPI app under `/api`, contract frozen in `docs/api/openapi.json`; real Auth0 sign-in tested locally; v1 data imported (1 note, 3 mocks) | B4 retro, CI run 47633803879 |

There is no frontend. After Auth0 sign-in, the app redirects to `/`, which returns a 404 problem, because nothing serves a page there. The owner saw this on 2026-12-06.

## Goal
1. A web app in `web/` that the owner can sign into for real (Auth0, Google), served by the same FastAPI process at the same origin. That origin is `http://localhost:8000` in dev and `https://caf-home.tailf901d2.ts.net` at D1.
2. **An app shell that F1 and F2 fill in without touching each other.** It has:
   - the layout and navigation
   - routing, with one stub page per F1/F2 area
   - session handling: sign in, sign out, an expired session, CSRF
   - error and empty states
   - a working Settings page, the first real screen
3. **A design system that F1 and F2 build from:**
   - tokens, base styles and components with frozen props
   - a gallery route showing every component in every state, in light and dark
4. **A typed API client generated from `docs/api/openapi.json`, with no hand-written API shapes.** CI fails if the client drifts from the snapshot.
5. **Frontend checks in CI next to the backend ones:** lint, type-check, build, unit tests, and browser tests.

## Scope
**In:**
- `web/`: one pnpm package, not a turborepo. 2.0 has one app, unlike v1's student and curator apps.
- **Backend changes, all small:**
  - FastAPI serves the built app with a fallback to the app's page for unknown paths, never under `/api`
  - an additive `Me.today` field (contract 1.1.0, see C5)
  - the dev sign-in uses the request's DB session (a B4 small fix, needed by the browser harness)
- **Generated client and wrapper:**
  - `web/src/api/generated.ts` from the snapshot
  - `web/src/api/client.ts`: `openapi-fetch` with problem+json errors, the CSRF header, 401 handling and TanStack Query defaults
- **Shell:**
  - rail navigation: Today, Plan, Library, Practice, Mocks, Revise, Attention, plus Settings and Sign out
  - page header and margin column (see Design direction)
  - error boundary, 404 page, loading skeletons
- **Session:**
  - sign-in screen (Auth0 redirect, with `return_to` kept)
  - sign out
  - an expired session returns to sign-in and then back to the same page
  - a CSRF refusal refreshes `/api/me` once and retries
- **Settings page** (`GET`/`PUT /api/settings`):
  - fields: exam date, papers, study weekdays, hours a week, minutes per topic, daily pages, revision intervals, show outdated
  - field errors come from `Problem.errors`
  - it states the planner capacity finding: v1's 20 h a week leaves 1,160 concepts unplaced, as measured in B4
- **Design system** in `web/src/ui/`:
  - tokens
  - Button, IconButton, Field (text, number, date, select, checkbox group), Dialog (including the confirm-with-preview pattern F2's unmark needs), Toast
  - Badge (outdated, pass 1–4, auto), ProgressFraction (`7/12`, double-ruled when complete)
  - TreeRow, Table, Tabs, SplitPane (text beside source page, for F1's reader)
  - EmptyState, ProblemMessage, Skeleton, KeyboardShortcut hint
  - **for R1's revision sheets (F0-5), presentational only, with no data fetching:**
    - SheetSection (a numbered panel with a title and its citation line)
    - TermGrid (term and definition)
    - ComparisonTable (rows compared across 2–4 columns)
    - Flow (boxes and arrows in a row or a tree, drawn in HTML and CSS; no Mermaid)
    - Formula (display and inline, lazy-loaded; see U12)
    - WorkedExample (given, steps, answer; AFM is mostly computation)
    - WeightBar (a chapter's share of the paper)
    - ExamHook (a callout)
    - SourceCite (a link to a document page that opens the source)
    - long-form reading styles for these blocks
  - a `/design` gallery route, available in dev and test builds only. It shows the sheet components filled with **neutral sample content**: generic finance formulas, invented page references and no ICAI text or page images. The repo is public, and ICAI-derived text, including drafted summaries, stays in `data/` (ignored).
- **Formats:**
  - dates as `6 Dec 2026` in Asia/Kolkata
  - figures with Indian grouping (`1,00,000`) through `Intl.NumberFormat('en-IN')`
  - tabular figures everywhere
- **Tooling:**
  - ESLint, Prettier, `tsc --noEmit`, Vitest (+ Testing Library), Playwright (Chromium and WebKit), axe-core
  - a browser-test server that starts a disposable Postgres, seeds `castudy.testing.api.seed_library`, and serves the built app
- **CI:** a `frontend` job. It installs from the lockfile, checks that the generated client is fresh, lints, type-checks, builds, and runs the unit tests and Playwright.

**Out (later stages):**
- **F1:** library tree, reader, search, practice, mocks, attention, ingest view
- **F2:** calendar, marking, plan, revisions, drag and drop
- **D1:** production deployment, caf-home and Tailscale Serve
- **R1 (after F1, F2 and D1):** the following stay out of F0
  - the sheet format and storage
  - the API
  - drafting, verification and the Revise page itself
  F0 adds only the components above and a Revise stub route.
- **Later:** mobile optimisation (the shell must not break at 375 px, but nothing is tuned for phones), offline support, invitees, internationalisation

## Contracts (frozen in L0, after approval)
1. **Repo layout:**
   - `web/package.json` (pnpm 12, `packageManager` pinned), `web/src/{api,ui,shell,pages,lib}`, `web/tests/{unit,browser}`
   - `web/pnpm-workspace.yaml` sets `minimumReleaseAge: 20160` (14 days), and exact versions are pinned from S1. TypeScript stays on **5.9.3**: TypeScript 7 has no JS compiler API, which openapi-typescript and typescript-eslint need (S1).
   - the build goes to `web/dist`, which is ignored
   - F1 owns `web/src/pages/{library,practice,mocks,attention}`; F2 owns `web/src/pages/{today,plan}`; R1 owns `web/src/pages/revise`; shared code stays in `ui/`, `api/` and `lib/`
2. **Generated client:**
   - `pnpm gen:api` runs `openapi-typescript ../docs/api/openapi.json -o src/api/generated.ts`
   - the file is committed
   - `pnpm check:api` regenerates it and fails on any diff (CI)
   - **Rule:** a backend contract change bumps `API_VERSION`, rewrites the snapshot and regenerates the client in the same commit
3. **API wrapper behaviour (`web/src/api/client.ts`):**
   - same-origin, relative `/api` URLs; cookies are sent automatically
   - **Errors:** any non-2xx becomes an `ApiProblem` with `status`, `code`, `title`, `detail` and `errors`. A proxy or HTML error page still becomes an `ApiProblem` (code `unexpected_response`).
   - **CSRF:** every non-GET request sends `X-CSRF-Token`, the token from the cached `/api/me`.
     - On 403 `csrf_rejected`: refetch `/api/me` once, then retry once.
   - **Expired session:** 401 `session_expired` clears the query cache and routes to `/sign-in?return_to=<current path>`.
   - **TanStack Query defaults:**
     - no retry on 4xx, 2 retries on network errors and 5xx
     - `staleTime` 30 s
     - query keys are built in one module, `api/keys.ts`
4. **Navigation manifest:**
   - `web/src/shell/routes.ts` exports the list of rail entries (`path`, `label`, `icon`, `owner: "F0" | "F1" | "F2" | "R1"`, lazy page)
   - Revise is an R1 entry whose stub says the sheets come after cutover
   - the router and the rail are built from it
   - browser tests visit every entry (C7)
5. **API 1.1.0 (additive only):**
   - `Me.today`: the owner's calendar day, from the existing `get_today` (Asia/Kolkata). The frontend never works out "today" from the browser clock.
   - `Problem.errors` items are typed as `FieldError {loc: (string|int)[], msg, type}`, the shape the server already sends (S2). Field errors then map to form fields without a hand-written type.
   - Error responses are declared as `application/problem+json`, which is what the server already sends. The snapshot says `application/json` (S2).
   - These are the only contract changes; the snapshot test and the client freshness check enforce them.
6. **Serving the app:**
   - when `web/dist/index.html` exists, `create_app` mounts `/assets` and sets `Cache-Control: public, max-age=31536000, immutable` itself, because `StaticFiles` sends none (S3)
   - other `GET` requests outside `/api` that accept `text/html` get `index.html` (`no-cache`)
   - unknown `/api/*` paths still return the 404 problem
   - `/api/docs` stays dev-only
   - the dist path is a setting (`CASTUDY_WEB_DIST`, default `web/dist`)
   - **Dev servers bind to `127.0.0.1`.** The dev sign-in trusts loopback clients, and the Vite proxy turns every request into a loopback request, so Vite on `0.0.0.0` would open the dev sign-in to the LAN (S3). The dev sign-in also gets the same Origin check as other writes.
7. **Design-system API:**
   - `web/src/ui/index.ts` exports every component with its props type
   - L0 writes the props types and plain implementations
   - lane A owns how they look and behave but not their props; changing a prop needs the integrator
   - pages never use raw colours or fonts, only tokens (lint rule)
   - the shell's margin is a grid column that rows place cells into, not absolutely positioned notes (S5)
   - `lib/format`: rupees as `₹` plus a non-breaking space plus `en-IN` grouping, so `₹ 1,000` never wraps (S5)
8. **Test hooks:**
   - components take accessible names; tests select by role and name, not CSS
   - no `data-testid` unless no role fits

## Design direction (owner decision F0-1)
**Brief, as understood:** a private study ledger for one CA Final candidate, used daily on a laptop for months until May 2027. It is not a SaaS dashboard or a marketing site. Its main jobs are to read an ICAI question beside its source page, to log what was studied today, and to see what's left. The subject's own vernacular is the accountant's ledger and the ICAI study material: ruled paper, ink, a red margin line, figures in columns, totals double-ruled.

**Proposal: keep v1's "ledger" identity, refined.** The owner has used it since September, and the 2.0 plan already lists v1's theme package for reuse. It's specific to the subject, not a generic look.

| Token | Hex | Role |
|---|---|---|
| Paper | `#F1F3F7` | canvas: cool, not cream |
| Ink | `#121A2E` | text and the 2 px top rule on panels |
| Ledger blue | `#2438A8` | the one action colour: links, primary buttons, focus |
| Margin red | `#C23A2C` | only the margin rule and "overdue / outdated" |
| Rail | `#101A36` | navigation rail |
| Rule | `#DCE2EE` | table and row rules |
| Hook amber | `#9A5B0E` | only ExamHook callouts on revision sheets (F0-5), the amber of the owner's college sheets; dark value tuned in S5 |

Dark mode uses v1's existing dark set, which is already tuned for contrast.

**Type:**
- **IBM Plex Sans** (variable: width 75–100%, weight 100–700, OFL, self-hosted from v1's files; L0 subsets the 537 KB TTF to Latin plus ₹ as woff2) for the interface; the condensed width is for page titles.
- **IBM Plex Serif** for extracted ICAI text in the reader and in practice. It echoes the printed study material beside it, and it's the same family as the interface but clearly distinct.
- Tabular figures throughout.
- Scale: 14 / 16 / 20 / 28 / 36 px, line height 1.5 for sans and 1.6 for serif. Reading text is held to about 70 characters.

**Layout (laptop, 1280×800 primary):**
```
┌──────┬──┬─────────────────────────────────────────────┐
│ rail │▌ │ Page title (Plex Sans condensed, 36)         │
│      │▌ │ one line of context                          │
│Today │▌ ├─────────────────────────────────────────────┤
│Plan  │▌ │ content, left-aligned                         │
│Libr. │▌ │                                               │
│Pract.│▌ │  Library: tree rows with 7/12, weightage      │
│Mocks │▌ │  Reader: [ extracted text | source page ]     │
│Attn. │▌ │                                               │
│      │▌ │                                               │
│Sett. │  │                                               │
└──────┴──┴─────────────────────────────────────────────┘
          ▲ margin column with the red rule. It holds what an
            accountant writes in the margin: the date on Today,
            the pass number on a concept, the marks on a question.
```

**Principles:**
- **The one bold element is the margin.** A single red vertical rule runs down every page, with the margin column beside it carrying the row's date, pass or marks. Everything else stays quiet: ink on paper, no gradients, no shadows, 4 px radius, and panels marked by a 2 px ink top rule rather than shadowed cards.
- **Totals are double-ruled.** A completed fraction (`13/13`) and a paper's total get the accountant's double underline. Nothing else is underlined that way.
- **Red means attention.** It's for overdue revisions, outdated law and the margin rule, nothing decorative.
- **Amber means exam hook,** and appears only on revision sheets. It is never used for warnings, which stay red.
- **Drafted text is labelled.** A revision sheet always shows "Drafted summary, check against source" and a SourceCite on every section. ICAI's own text stays in Plex Serif, and drafted sheets use Plex Sans, so the two are never confused.
- **Plain words** for labels: "Today", "Mark as studied", "Unmark 3 topics", "Start mock". No all-caps eyebrows, no middle-dot meta strings, no arrows appended to buttons, no monospace labels.
- **Motion only answers actions:** expanding a tree row, confirming a mark, a toast appearing. No entrance animations. `prefers-reduced-motion` turns all of it off.
- **Floor:** WCAG AA contrast in both themes, visible focus (3 px ledger blue), and full keyboard use of the rail, dialogs and forms.

**Checked against generic defaults:**
- The palette is cool paper with ink blue, not warm cream with a clay accent.
- The red is confined to one structural meaning.
- v1's display face, Bricolage Grotesque, is dropped. It's a fashionable grotesque that doesn't belong to the subject; Plex Sans condensed plus Plex Serif keeps one family with two clear roles.
- Rejected:
  - a dashboard of identical cards on the Today page (F2 gets a ledger-style day list instead)
  - numbered section markers, since nothing in the shell is a sequence

**Alternatives for the owner:**
- (b) a new identity, which needs a design spike before L0
- (c) v1's look unchanged, including Bricolage

## Lanes (after L0, in parallel worktrees)
2.0-plan says F0 is a single lane. The B1–B4 retros show that freezing interfaces first lets parallel lanes merge cleanly, so this plan proposes L0 plus two lanes (owner decision F0-2).

| Lane | Owns | Model |
|---|---|---|
| **L0** (integrator, serial) | Contracts 1–8: scaffold, pinned toolchain, generated client and wrapper, token CSS, `ui/index.ts` props, route manifest, `Me.today`, app serving, dev sign-in fix, CI job, browser-test server | integrator |
| **A — design system** | `web/src/ui/**`, `web/src/styles/**`, fonts, `/design` gallery, Vitest and axe tests for components | Sonnet |
| **B — shell and session** | `web/src/shell/**`, `web/src/pages/{sign-in,settings,not-found}`, stub pages for F1/F2 areas, `web/tests/browser/**` for shell, session and settings | Sonnet |

Merge order: A, then B, with every check after each merge, frontend and backend.

## Spikes to run before approval (cheap, local, no ICAI or production traffic)
- **S1 Toolchain:**
  - scaffold React 19 + Vite + Tailwind 4 + TanStack Query 5 + React Router (7 planned, 8 found) on the local Node 26 / pnpm 12.6
  - record the versions that build and type-check, and pin them
  - fallback: v1's known-good set (Vite 6, Tailwind 3.4, React Router 6)
- **S2 Client generation on our schema:**
  - generate from `docs/api/openapi.json` and type-check four calls: `GET /me`, `PUT /settings`, `GET /concepts/tree`, and a 422 problem
  - watch for the `StudySettings-Input/-Output` split, problem+json responses and cursor pages
  - fallback: a small `api/overrides.ts` of type aliases, never hand-written response shapes
- **S3 Dev sign-in loop:**
  - confirm a real Auth0 sign-in lands in the built app served by `caf2 serve` on `:8000`, now that `/` serves the app
  - confirm that Vite on `:5173` with an `/api` proxy works through the dev sign-in when `CASTUDY_ALLOWED_ORIGINS=http://localhost:5173` (Origin check, cookie, CSRF)
  - fallback: develop against the built app only
- **S4 Browser harness:**
  - measure Playwright Chromium and WebKit start-up on macOS and on ubuntu-24.04 in CI, with the disposable Postgres and seed
  - target under 60 s to the first test
  - fallback: WebKit runs locally only
- **S5 Design proof:**
  - one static page with the tokens, the margin rule, a tree row, a reader split and a settings form, in light and dark
  - **plus one revision-sheet panel from a P2 AFM chapter,** drafted under the R1 rules (cited, then checked against its pages). It uses every sheet component, including a formula and a worked example. It's the owner's first look at a CA sheet and the gallery's sample content.
  - try formula rendering here: Temml (LaTeX to native MathML, small) against KaTeX. Record the size and the result in Chromium and WebKit.
  - screenshot it for the owner before F0-1 is decided

## Spike results (2026-12-08)
All spikes ran locally on disposable data. The dev database was read for AFM facts only and never written. The spike files are in `data/spikes/F0/` (ignored): `s1-app/`, `s3_server.py` and `s5/` with `shots/`.

| Spike | Result | Plan change |
|---|---|---|
| S1 Toolchain | Builds, type-checks, lints and tests on Node 26.4 / pnpm 12.6 with a 14-day release-age guard. Pins: react 19.3.1, react-router **8.5.2** (8 is current; the plan said 7), @tanstack/react-query 5.108.4, vite 8.3.8, @vitejs/plugin-react 6.3.0, tailwindcss and @tailwindcss/vite 4.3.5, typescript **5.9.3**, typescript-eslint 8.74.0, eslint 10.15.0, prettier 3.10.1, vitest 5.1.1, @testing-library/react 16.3.3, jsdom 31.0.1, @playwright/test 1.65.1, @axe-core/playwright 4.14.1, openapi-typescript 7.13.0, openapi-fetch 0.17.0, temml 0.14.0. A minimal shell with a lazy route: **112 KB gzip initial JS** (budget 250). | C1: TS 5.9.3 and the age guard. TypeScript 7 broke openapi-typescript (`ts.factory` is undefined). |
| S2 Client | 41 operations generate in 0.06 s. `GET /me`, `PUT /settings` (the Output type is accepted as the Input body), `GET /concepts/tree` (the required `paper` was caught by the type check) and cursor pages all type-check. There is **no alias file**. Gaps: field errors are untyped `Record<string, unknown>`, and errors are declared as `application/json`. | C5: `FieldError` and problem+json in 1.1.0. ESLint's `only-throw-error` rule confirms the wrapper must throw an `ApiProblem` class. |
| S3 Dev loop | On a disposable seeded Postgres (ready in 2.5 s), directly on `:8000` and through Vite's `/api` proxy on `:5173`: the dev sign-in, `/me`, settings GET and PUT, and CSRF all worked. A PUT without the token gets 403 problem+json, an unknown Origin gets 403 `csrf_rejected`, and a bad body gets 422 with `loc` like `["body","hours_per_week"]`. The C6 prototype serves `index.html` for `/library/123`, a 404 problem for `/api/x`, and still serves `/api/docs`. `/api/auth/login?return_to=/library` redirects to Auth0 with the `:8000` callback. **On 2026-12-09 the owner signed in with Google through Auth0 on this spike server and landed on `/library` showing "Signed in as …".** Exit 3 is repeated on the real L0 build against the dev DB, which adds the account-5 and sign-out checks. | C6: bind Vite to loopback, set the immutable cache header and add the dev sign-in Origin check. |
| S4 Browser | macOS: a cold server start of 2.5 s, then Chromium and WebKit tests (sign-in, shell, lazy route) in 7.1 s, so about 10 s in all (target 60 s). The ubuntu-24.04 CI half needs a pushed workflow, so it moves to L0's first CI run. The U6 fallback stands. | none |
| S5 Design | Ledger tokens, the margin, the rail, a tree with double-ruled totals, the reader split, Settings with a 422 field error, and a cited AFM sheet section (10.8 Exchange rate theories, pp. 10.17–10.21). Shot in Chromium and WebKit, light and dark (`s5/shots/`). **axe: 0 violations** in both themes once heading order was fixed; **no horizontal scroll at 375 px** once the Table scrolls inside its own box. | C7: margin grid column, `₹` non-breaking space, Table owns its overflow. U12 resolved. |

**Carried to R1 (from S5, AFM chapter 10):**
- **Page text garbles formulas** (fraction layout is lost). Sheets are drafted from rendered pages, and a formula is verified against the render, not by matching text. The "ground formulas in the cited page text" check in 2.0-plan applies to figures and section numbers only.
- **The source has its own errors:** p. 10.18 prints uncovered IRP with "r + r_D", and p. 10.20's first IFE form mixes P_D with ΔP_F. The sheet shows the standard form and states what is printed (the `printed` note in S5). R1 decides this policy formally.
- **Topic-level tagging is skewed in AFM:** the last topic, "Conclusion" (pp. 54–108), holds the chapter's illustrations, so 99 of chapter 10's items land on it. "How often examined" is shown per chapter (250 for chapter 10) until the tree splits the illustrations out (F1 or R1).
- The weight bar needs a stated scale. S5 scales to the largest chapter (13.92%) and says so.

## Uncertainty register
| # | Unknown | Risk | Resolution | Fallback | Owner? |
|---|---|---|---|---|---|
| U1 | Toolchain on Node 26 / pnpm 12 | Build or type errors from very new majors | S1, then pin exact versions | v1's versions | no |
| U2 | openapi-typescript on our schema | Awkward or wrong types (Input/Output split, problem+json) | S2 | Thin alias file | no |
| U3 | Dev auth with Vite | The Auth0 callback is fixed to `:8000`, so Vite never receives it | Serve the built app on `:8000` (C6); Vite uses the dev sign-in through its proxy (S3) | Built app only | no |
| U4 | The app fallback swallowing API 404s or docs | The frontend shows HTML where a problem was expected | C6 rules plus a test: unknown `/api/x` gives 404 problem+json; `/library/123` gives `index.html` | — | no |
| U5 | Owner day vs browser clock | Wrong "today" when travelling or near midnight | `Me.today` (C5) | Format in `Asia/Kolkata` with `Intl` on the client | no |
| U6 | WebKit and disposable Postgres in CI | Slow or flaky browser job | S4; one worker; traces kept on failure | Chromium in CI, WebKit locally | no |
| U7 | Font licence and variable widths | Missing condensed width or a licence problem | v1 ships Plex Sans variable with OFL text; add Plex Serif (OFL) | System stack | no |
| U8 | Design direction | Rework in F1/F2 if the look changes later | S5 screenshot, then F0-1 | Option (c) | **yes** |
| U9 | Contract drift during F1/F2 | Generated types silently stale | `check:api` in CI (C2) | — | no |
| U10 | Bundle size on the tailnet | Slow first load | Route-level lazy loading; budget in exit criteria | Split the gallery and charts later | no |
| U11 | A test that checks nothing | A suite that's green but empty, like B4's route test | Route and component tests assert their counts against the manifest and `ui/index.ts` exports | — | no |
| U12 | Formula rendering for AFM (CAPM, Black–Scholes, interest rate parity) | Heavy bundle or poor WebKit output | **Resolved (S5):** Temml pre-rendered to native MathML when the sheet is stored. There is no runtime JS, the markup is 9× smaller than KaTeX's, and it renders well in Chromium and WebKit. `Formula` takes MathML. | KaTeX, pre-rendered | no |
| U13 | Diagrams on sheets | Mermaid is large and hard to theme; the owner's sheets use it | Flow component drawn in HTML and CSS; R1 drafts flows as structured steps | Inline SVG per block, decided in R1 | no |
| U14 | Sheet components frozen before R1 exists | Props don't fit the format R1 settles on | Props stay presentational and are built from the S5 AFM panel; R1 may add props through the integrator | R1 extends `ui/` | no |

## Owner decisions (all taken by the owner on 2026-12-08)
- **F0-1 Design direction: (a)** keep the ledger identity, refined as above, with the amber exam-hook token added. **Confirmed on 2026-12-09** after the owner saw the S5 screenshots. The alternatives were (b) a new identity and (c) v1 unchanged.
- **F0-2 Lanes: (a)** L0, then lanes A and B in parallel worktrees. The alternative was (b) a single lane.
- **F0-3 Serving: (a)** FastAPI serves the built app at the same origin: one process, one origin for cookies and CSRF, and one image for D1. The alternative was (b) a separate static server.
- **F0-4 Dark mode: (a)** both themes ship in F0, and the gallery, the axe checks and the screenshots cover each. The alternative was (b) light only.
- **F0-5 Revision sheets:**
  - LLM-drafted, cited and verified sheets are allowed as the one labelled exception to "no LLM content" (option a).
  - They are built in stage R1, after F1, F2 and the D1 cutover, starting with P2 AFM.
  - F0 prepares for them only: the sheet components, the amber token, a Revise stub route and the S5 AFM panel.

## Exit criteria
| # | Criterion | Evidence |
|---|---|---|
| 1 | All checks green locally and in CI | ruff, strict mypy, pytest (with the new serving and `Me.today` tests); `pnpm lint`, `type-check`, `build`, `test` (Vitest), Playwright on Chromium and WebKit. Exit codes captured before any pipe (B1 lesson). |
| 2 | Contract | API 1.1.0 snapshot test passes. `pnpm check:api` shows no diff. No hand-written type describes an API response (lint or grep check). |
| 3 | Real sign-in | **Owner does this**, since agents never take credentials: in a browser, Google sign-in through Auth0 on `caf2 serve` lands on Today. The page shows the owner's name, and the session row is on account 5. A deep link (`/settings`) survives the round trip. Sign out revokes the session. |
| 4 | Session edges | Playwright on the disposable DB: an expired session goes to sign-in with `return_to` and back; a CSRF refusal triggers one `/me` refresh and a successful retry; a 5xx shows `ProblemMessage` with a retry. |
| 5 | Settings | Round trip in the browser. Field errors from a 422 appear on the right field. The planner capacity note shows. Reload keeps the values. |
| 6 | Shell and routes | Every manifest route renders its page or stub; the test asserts that the number visited equals the manifest length and is more than 0 (U11). Unknown paths show the 404 page; unknown `/api/*` gives problem+json. |
| 7 | Design system | The gallery shows every `ui/index.ts` export in every state, light and dark. The test compares the export count to the gallery count. axe finds 0 serious or critical violations on the gallery, the shell and Settings. The rail, dialogs and Settings work by keyboard alone. Reduced motion disables transitions. At 375 px there is no horizontal scroll. |
| 8 | Look | Screenshots of the shell, Settings and gallery in both themes are in `data/spikes/F0/` (ignored), and the owner reviews them. Checked against the principles: no all-caps labels, red only for its one meaning. |
| 9 | Speed | Production build: initial JS ≤ 250 KB gzip, with F1/F2 pages lazy. On `caf2 serve` locally, the shell is interactive within 1 s, and its first load makes at most 2 API calls (`/me`, plus the page's own). |
| 10 | No side effects | Browser tests use only disposable databases. The dev DB counts are unchanged before and after (B4 lesson: the dev sign-in once committed a test account). |
| 11 | Retro | `docs/stages/F0-retro.md` and the README row. |

## Lessons carried in (B0–B4 retros)
- **Contracts first, then lanes:** B1–B4 lanes merged with almost no conflicts when interfaces were frozen in L0 (C1–C8).
- **Tests can pass by checking nothing.** B4's "every route needs a session" test looped over zero routes, so every count-based test asserts its denominator (U11).
- **Evidence runs can leak writes.** B4's dev sign-in committed outside the request session, so it gets fixed in L0 and browser tests never touch the dev DB.
- **Pipes hide failures.** A `tail` once masked a pytest failure (B1). CI is the authority, and local scripts capture exit codes.
- **Shell aliases hang commands** (`cp -i`, eza): use `command cp` and globs (B2).
- **Real data finds what fixtures miss:** B2's audit and B4's empty v1 note. Exit 3 and 5 run against the owner's real account and settings, not only the seed.
- **The owner's day is Asia/Kolkata** (B4), so `Me.today` is served by the API, not computed in the browser.
- **The planner doesn't fit with v1 defaults** (B4: 1,160 concepts unplaced at 20 h a week). Settings is the first real page, so the owner can fix the inputs before F2's plan view exists.
- **Cheapest model that fits:** the lanes are Sonnet. No Haiku audit is planned, since F0 makes no content; the owner reviews screenshots instead.

## Carry-ins from B4 (not F0 work unless listed above)
- F1:
  - mockability gaps (doc 421 and suggested-answer attention items)
  - the leftover queue (2,421) with one-click tagging
  - O5's default of hiding outdated items
- F2:
  - the overload and unplaced report shown prominently
  - `PlanDraft.unplaced` per pass
- Later:
  - `authlib.jose` → `joserfc`
  - the v1 themed-chapter mapping
  - ~~P2's May 2027 edition~~ **resolved on 2026-12-08:**
    - The May 2027 applicability notice (source item 117) names AFM's **November 2024 edition, reprinted August 2025**. The stored files (docs 268–284) carry exactly that imprint.
    - `2026-05` is only the ICAI listing page's attempt label (`sm-final-p2-may2026`).
    - The P2 tree is current for May 2027 and needs no rebuild. D3's rebuild applies only if ICAI issues a new AFM edition for a later attempt.
- **Done since the B4 retro:** the lane worktrees were deleted on 2026-12-06 with the owner's OK, and the Auth0 production callback has been added.

## Rough size
- L0: about half a day, mostly toolchain and client generation.
- Lanes A and B: about a day each, in parallel.
- Integration and evidence: about half a day.
- Stage branch: `f0-shell`, merged into `v2`.
