# Writing the interface text

How to write and translate the text people read in Fullscope. The strings live in [`en.json`](../../frontend/src/locales/en.json) and [`es.json`](../../frontend/src/locales/es.json); how they're loaded is in [ADR-0011](../adr/0011-frontend-i18n-with-react-i18next.md).

## Tone

- Plain words, sentence case, active voice. Name things as the user knows them, not as the code does.
- Buttons say what happens: "Save balance", "Add account", not "Submit".
- An action keeps its name everywhere: the "Delete" button's confirmation asks "Delete the balance of Jan 31, 2026?".
- Errors say what's wrong and how to fix it, without apologising: "Use a point for decimals, e.g. 1234.56."
- Empty states are under 14 words, and their title and button answer each other.
- Full sentences end with a full stop; headings, labels and buttons don't.
- Use "…" (one character) for an action that opens a choice ("Import…") and for "Loading…".
- Spanish addresses the user as *tú* ("Crea tu cuenta", "Revisa el formulario"), quotes names with «», and writes "p. ej." where English writes "e.g.".
- Each language is written as a native speaker would say it, not translated word by word.

## Glossary

| English | Spanish |
|---|---|
| net worth | patrimonio neto |
| asset, liability | activo, pasivo |
| account | cuenta |
| balance | saldo |
| amount owed | importe adeudado |
| exchange rate (short: rate) | tipo de cambio (short: tipo) |
| base currency | moneda base |
| allocation | distribución |
| overview | resumen |
| settings | ajustes |
| export, import | exportar, importar |
| sign in, sign out | iniciar sesión, cerrar sesión |
| setup code | código de configuración |
| delete | eliminar |

Account types are under `accountType` in both files.

## Amounts, dates and numbers

- Never write the user's amounts, rates or dates into a string. Pass them as placeholders, formatted by [`format.ts`](../../frontend/src/format.ts): `formatAmount`, `formatPercent`, `formatNumber`, `formatDate`. These use the interface language's conventions (`Intl`).
- Example numbers in a string use that language's decimal separator: "e.g. 1234.56" in English, "p. ej. 1234,56" in Spanish.
- Amount inputs take only the language's decimal separator and no thousands separator (`parseAmount` in `format.ts`). Hints and errors about input say so.
- Prepositions before a date depend on what the date is:

  | Date of | English | Spanish |
  |---|---|---|
  | A value as of that day | "Net worth on {{date}}" | "Patrimonio neto a {{date}}" |
  | A record dated that day | "the balance of {{date}}" | "el saldo del {{date}}" |

## Add or change a string

1. Add the key to `en.json` under the group for its screen (`accounts`, `rates`, …).
2. Add the same key to `es.json`. `pnpm exec tsc --noEmit` fails while it's missing.
3. Use it in the component with `t("group.key")`, passing values as `{{placeholders}}`. Keep the placeholders identical in both files.
4. Remove keys no component uses any more, from both files.
