---
status: proposed
date: 2026-11-30
decision-makers: Juanma
---

# Frontend routing: React Router in declarative mode

## Context and Problem Statement

V2 splits the single page into several, each with its own URL (#38), one of them with a parameter (`/accounts/:id`). Which library, if any, maps URLs to pages? Constraints: React + Vite SPA in TypeScript ([ADR-0005](0005-frontend-react-vite-spa.md)); no outbound calls ([ADR-0008](0008-local-only-no-outbound-calls.md)). The backend already returns `index.html` for any non-API path ([main.py](../../backend/fullscope/main.py)), so any client-side router works without server changes.

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks | Outbound call |
|---|---|---|---|---|---|---|
| [React Router](https://reactrouter.com/start/declarative/routing), declarative mode | `<BrowserRouter>`, `<Routes>`, `<NavLink>` with an active state, `useParams`, nested layouts with `<Outlet>` | None | One package, two small deps; the most used React router | Routes as JSX; other routers use the same ideas | A major version every year or two ([modes](https://reactrouter.com/start/modes)); framework mode is a different product we ignore | No |
| [wouter](https://github.com/molefrog/wouter) | `<Route>`, `<Switch>`, `<Link>`, `useParams`; covers our five pages | None | One package, two tiny deps; one main maintainer | Low; API mirrors React Router's | Fewer docs and examples; partial React Router API | No |
| [TanStack Router](https://tanstack.com/router/latest/docs/framework/react/guide/file-based-routing) | Fully typed routes, params and search params | None | Recommended setup is file-based, with a Vite plugin that generates the route tree ([route trees](https://tanstack.com/router/latest/docs/routing/route-trees)) | High: generated route file, its own conventions | Code-based routing is "not recommended for most applications" by its own docs | No |
| No library | A switch on `location.pathname`, our own `<Link>` with `history.pushState` | None | We write links, back/forward, params and the active-link state | None | We rebuild and test what libraries already do | No |

Sizes are the projects' own claims (wouter: 2.1 KB gzipped vs 18.7 KB for React Router, [README](https://github.com/molefrog/wouter)); either is negligible for an app served from the local machine.

## Decision Outcome

Recommended option: "React Router, declarative mode", because it is the standard React router with the most documentation, it is what comparable apps use (Actual Budget's web client), and declarative mode is a few components and hooks with no build step. Pending Juanma's decision.

### Consequences

* Good, because the app shell is one `<Outlet>` layout and the nav uses `<NavLink>` for the current page.
* Good, because tests render pages inside `<MemoryRouter>` at a given URL.
* Bad, because major versions change imports and APIs (v8 dropped `react-router-dom`); Dependabot PRs for majors need a read of the upgrade guide.
* Only declarative mode is used: no data loaders, actions or framework mode. Data keeps loading as today.

## More Information

* wouter lost narrowly: it fits, but React Router's docs, examples and user base matter more to one maintainer than ~16 KB. A good fallback if React Router's churn hurts.
* TanStack Router lost: its recommended setup adds a code generator and typed-route machinery that five pages don't need.
* No library lost: back/forward, links, params and the active state are easy to get subtly wrong and we'd own the tests.
* Comparable apps: [Actual Budget](https://github.com/actualbudget/actual/blob/master/packages/desktop-client/package.json) depends on `react-router`.
* Revisit if V3+ needs data loading per route, or React Router's majors become a burden.
