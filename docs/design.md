# Design

The visual rules for Fullscope's interface. Every UI pull request is checked against the [checklist](#checklist-for-a-ui-change) at the end.

## Direction: Observatory

- A calm instrument for reading your finances: navy ink, one teal accent, plenty of space.
- Each page leads with the answer to one of the [vision](vision.md)'s questions: what I own and owe, my net worth, how it changed, how it is distributed.
- One element per page stands out (on the overview: the net worth figure and its chart). Everything else stays quiet.

## Colour

Tokens live in [`frontend/src/app.css`](../frontend/src/app.css), with light values and dark values chosen by `prefers-color-scheme`. Each token becomes Tailwind utilities (`bg-surface`, `text-muted`, `border-border`).

| Token | Use |
|---|---|
| `bg`, `surface` | Page background; raised areas such as inputs and prompts |
| `text`, `muted` | Main text; secondary text and inactive navigation |
| `border`, `track` | Lines that separate; the empty part of a bar |
| `accent` | Primary action, current navigation item, focus, links, the net worth line, the logo's rising line, the allocation bars. Nothing else. |
| `liability` | Liabilities only |
| `warning` | Incomplete data, such as a missing exchange rate |
| `danger` | Errors |

A new colour is a new token in `app.css`, defined in both themes: [`contrast.test.ts`](../frontend/src/contrast.test.ts) fails otherwise. A new text colour also joins that test's list, which requires 4.5:1 on `bg` and `surface`.

## Type

- IBM Plex Sans, bundled with the app through `@fontsource-variable/ibm-plex-sans` ([`main.tsx`](../frontend/src/main.tsx)). Its digits are tabular, so amounts line up.
- One typeface only.

## Logo

- The mark is a lens with a rising line that ends in an arrow: `Logo` and `Wordmark` in [`logo.tsx`](../frontend/src/logo.tsx).
- Files: [`favicon.svg`](../frontend/public/favicon.svg), [`favicon-32.png`](../frontend/public/favicon-32.png) and [`apple-touch-icon.png`](../frontend/public/apple-touch-icon.png) for the browser; [`logo-light.png`](logo-light.png) and [`logo-dark.png`](logo-dark.png) for the README.

## Checklist for a UI change

Layout:

- Group with space and alignment first. Add a border only where it separates something; don't put every section in a card.
- Corner radii follow hierarchy. A rounded box nested in another uses the outer radius minus the padding.
- No ALL-CAPS labels, no `A · B · C` strings of metadata, no `→` on buttons, no monospace for small data labels, no tinted backgrounds as decoration.
- Desktop first, and still usable at 320 px wide with no sideways scrolling.
- Checked in light and dark.

Money:

- Amounts use tabular digits, right-aligned in tables.
- A liability or a loss shows a sign or a word, never colour alone.
- Every figure can be traced to the records behind it.
- Amounts, dates and percentages are formatted per language ([`format.ts`](../frontend/src/format.ts)).
- Charts and bars tell categories apart by label or position, not only by colour.

Text:

- Every string goes through `frontend/src/locales/en.json` and `es.json` ([ADR-0011](adr/0011-frontend-i18n-with-react-i18next.md)), written as a native speaker would, not translated word by word.
- Empty states are under 14 words, and their title and button answer each other.

Assets and motion:

- Fonts, icons and images are bundled; no CDN ([ADR-0008](adr/0008-local-only-no-outbound-calls.md)).
- Motion is CSS transitions only, none under `prefers-reduced-motion`.
- Screenshots in issues and PRs use generated fake data.
