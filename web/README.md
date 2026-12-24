# web — CA Study Guide 2.0 frontend

One React 19 / Vite 8 / Tailwind 4 / TanStack Query 5 / React Router 8 app, served by the
FastAPI process at the same origin (`caf2 serve` serves `web/dist` at `/`). Contracts and
decisions: [docs/stages/F0-plan.md](../docs/stages/F0-plan.md).

## Commands

```sh
pnpm install --frozen-lockfile
pnpm dev            # Vite on 127.0.0.1:5173, /api proxied to caf2 serve on :8000
pnpm build          # production build -> dist/ (served by caf2 serve)
pnpm build:test     # test build -> dist-test/ (adds /design and the dev sign-in button)
pnpm lint && pnpm type-check && pnpm format:check
pnpm test           # Vitest (tests/unit)
pnpm test:browser   # Playwright, Chromium and WebKit, against a disposable seeded database
pnpm gen:api        # regenerate src/api/generated.ts from docs/api/openapi.json
pnpm check:api      # CI: client fresh, no hand-written API shapes
pnpm check:size     # CI: initial JS <= 250 KB gzip
```

Toolchain: Node 26, pnpm 12, **TypeScript 5.9.3** (TypeScript 7 has no JS compiler API, which
openapi-typescript and typescript-eslint need). `pnpm-workspace.yaml` holds new releases back
14 days; don't bypass it. Vite binds `127.0.0.1` on purpose: the dev sign-in trusts loopback.

Dev with Vite: run `CASTUDY_ALLOWED_ORIGINS=http://localhost:5173 uv run caf2 serve`
alongside `pnpm dev`. Auth0 callbacks go to `:8000`, so a real sign-in uses the built app on
`:8000`; Vite uses the dev sign-in.

## Layout and ownership

| Path                                           | Owner         | What                                                                            |
| ---------------------------------------------- | ------------- | ------------------------------------------------------------------------------- |
| `src/api/`                                     | integrator    | `generated.ts` (never edit), `client.ts` (wrapper), `keys.ts` (every query key) |
| `src/ui/`                                      | design system | components; props are frozen in `ui/index.ts`                                   |
| `src/styles/`                                  | design system | tokens, fonts, base and component CSS                                           |
| `src/shell/`                                   | shell         | router, header, session; `manifest.ts` holds the navigation and its sections    |
| `src/lib/`                                     | shared        | `format.ts`, `theme.ts`, `links.ts`                                             |
| `src/features/`, `src/styles/features.css`     | F1 lane A     | shared feature components (ConceptTree, ItemView, ...); props frozen in L0      |
| `src/pages/{library,practice,mocks,attention}` | F1            |                                                                                 |
| `src/pages/{today,plan}`                       | F2            |                                                                                 |
| `src/pages/revise`                             | R1            |                                                                                 |
| `src/pages/{settings,sign-in,not-found}`       | F0            |                                                                                 |
| `src/pages/design`                             | design system | `/design` gallery, dev and test builds only                                     |

## Rules

- **API types come only from `generated.ts`.** Alias them (`type Me = Schemas["Me"]`), never
  restate them. A contract change bumps `API_VERSION`, rewrites the snapshot
  (`uv run caf2 api-schema --write`) and regenerates the client in the same commit.
- **Call the API through `api` and `unwrap` from `api/client.ts`.** Errors arrive as
  `ApiProblem` (`status`, `code`, `title`, `detail`, `errors`, `fieldErrors()`); CSRF, the
  one-shot CSRF retry and the expired-session redirect are handled there.
- **Today is `Me.today`**, never the browser clock. Format days with `lib/format`.
- **Pages and the shell use tokens only** (lint): token utilities such as `bg-paper`,
  `text-secondary`, `border-rule`, or `ui/` components. Tailwind's default palette is removed.
- **Tests select by role and accessible name**; `data-testid` only when no role fits.
- **Cross-owner pieces (F1/F2 L0):** link to another owner's pages only through `lib/links.ts`;
  after a write, `invalidate(STALE_AFTER.<kind>)` (`client.ts`, `keys.ts`); list endpoints use
  `useCursorList`; new pages call `expectOneMarginColumn`, and two-column pages
  `expectPageGrid`, in their browser specs.
- Routes: add a page by adding an entry in `shell/manifest.ts` (with its `section`); owners nest their own
  sub-routes under their entry's path (`/library/*`). Source pages link through
  `lib/links.ts` `sourcePageHref`.
- ICAI text, page images and drafted sheets never go in this directory (the repo is public).
  The gallery uses neutral sample content.
