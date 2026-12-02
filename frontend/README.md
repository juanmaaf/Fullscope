# Frontend

React + Vite SPA in TypeScript, Tailwind CSS v4 ([ADR-0005](../docs/adr/0005-frontend-react-vite-spa.md)). Install [pnpm](https://pnpm.io); it downloads the Node version in `package.json`.

| Task | Command |
|---|---|
| Install | `pnpm install` |
| Run (port 5173, `/api` proxied to the backend on 8000) | `pnpm exec vite` |
| Test | `pnpm exec vitest run` |
| Lint and types | `pnpm exec eslint . --max-warnings 0 && pnpm exec tsc --noEmit` |
| Build | `pnpm exec vite build` |

UI text lives in `src/locales/en.json` and `es.json` ([ADR-0011](../docs/adr/0011-frontend-i18n-with-react-i18next.md)). Add each new key to both; `tsc` fails if `es.json` misses one.
