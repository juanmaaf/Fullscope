---
status: accepted
date: 2026-11-29
decision-makers: Juanma
---

# Frontend i18n: react-i18next with bundled translations

## Context and Problem Statement

From v0.2.0 the UI is translatable, in English and Spanish to start. Which library, if any, holds the translated strings, picks the language and handles plurals? Constraints: React + Vite SPA in TypeScript ([ADR-0005](0005-frontend-react-vite-spa.md)); translations ship in the image, with no calls out ([ADR-0008](0008-local-only-no-outbound-calls.md)); amounts are decimal strings and are never turned into floats ([ADR-0004](0004-sqlite-money-as-integer-minor-units.md)).

## Considered Options

| Option | Fit | Work for self-hosters | Maintenance | Lock-in | Risks | Outbound call |
|---|---|---|---|---|---|---|
| [react-i18next](https://react.i18next.com/) | JSON file per language, `t()` hook, plurals, keys typed from the bundled English file ([docs](https://www.i18next.com/overview/typescript)) | None | Two runtime packages, widely used | Plain key/value JSON that translation tools read | Larger runtime than a compiler | No, with translations bundled (no HTTP backend plugin) |
| [react-intl (FormatJS)](https://formatjs.github.io/docs/react-intl/) | ICU messages, `<FormattedMessage>` and `useIntl` | None | One runtime package; extraction is a separate CLI | ICU message format | ICU syntax is heavier to read and write | No |
| [Lingui](https://lingui.dev/) | Macros write messages in place; a CLI extracts catalogs | None | Vite plugin, a Babel macro transform ([setup](https://lingui.dev/tutorials/setup-vite)) and an extract step | Macros in the source | Build setup has changed across versions | No |
| [Paraglide JS](https://github.com/opral/paraglide-js) | Compiler: each message becomes a typed function; unused ones are tree-shaken | None | Vite plugin; younger project | inlang message format | Smaller community; bundle-size claims are the project's own | No |
| No library | A typed `en.ts` dictionary that `es.ts` must match, plus `Intl.PluralRules` | None | Our own plurals, interpolation and fallback | None | We rebuild what libraries already test; translators get an ad hoc format | No |

Every option formats numbers and dates with the browser's [`Intl`](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl) APIs.

## Decision Outcome

Chosen option: "react-i18next", because it is widely used (Actual Budget among comparable apps), needs no build step, keeps translations in plain JSON any contributor or tool can edit, and types its keys from the bundled English file.

### Consequences

* Good, because a misspelled key fails `tsc`, and so does a key missing from `es.json`, which is assigned to the English file's type; CI catches both.
* Good, because adding a language is one JSON file.
* Bad, because the runtime is larger than a compiler's output; acceptable for an app served on the local machine.
* Translations are imported into the bundle; `i18next-http-backend` and any remote loading are not used.
* The language follows the browser's preferred languages, falling back to English, unless the user chose one in Settings (see the 2026-12-08 note).
* Amounts are shown with `Intl.NumberFormat` from their decimal strings, never through `Number`. A string argument is formatted exactly ([MDN](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/NumberFormat/format#parameters)) in current Chrome, Firefox and Safari ([compatibility](https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/NumberFormat/format#browser_compatibility)); older browsers aren't supported.
* Amount inputs accept only the UI language's decimal separator (`.` in English, `,` in Spanish) and no thousands separators, so an English `12,500` is rejected rather than read as 12.5; the frontend sends a decimal string with `.`, as today.

## More Information

* react-intl lost because ICU syntax is harder to read for one maintainer and two languages. Lingui lost on build complexity (a Babel macro step). Paraglide lost on maturity and community size. No library lost because we would maintain plurals, fallback and a translation format ourselves.
* Comparable apps: [Actual Budget](https://actualbudget.org/docs/contributing/i18n) uses i18next, with English text as keys, and translates on Weblate.
* Revisit if bundle size becomes a real problem, or a later language needs something i18next lacks.
* 2026-12-08 (#206): Settings can override the browser language (English or Spanish). The choice is kept in `localStorage` in this browser only; no key means the browser's language.
