import i18n from "./i18n";

// Display formats in the UI language (ADR-0011), by default the current one.
// Display only: stored values and the API are unchanged.
// Amounts arrive as decimal strings (ADR-0004) and go to Intl as strings, never through Number,
// so every digit is kept (https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/NumberFormat/format#parameters).

type Decimal = Intl.StringNumericLiteral;

// The currency sets the minor digits (JPY 0, EUR 2, KWD 3). "-0.00" shows as 0.
export function formatAmount(value: string, currency: string, lang = i18n.language): string {
  return new Intl.NumberFormat(lang, { style: "currency", currency, signDisplay: "negative" }).format(value as Decimal);
}

// The API's shares are already percentages ("99.3"): the "percent" unit doesn't multiply by 100.
export function formatPercent(value: string, lang = i18n.language): string {
  return new Intl.NumberFormat(lang, { style: "unit", unit: "percent" }).format(value as Decimal);
}

// A calendar date (YYYY-MM-DD) is built and shown in UTC, so no time zone can shift the day.
export function formatDate(isoDate: string, lang = i18n.language): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  return new Intl.DateTimeFormat(lang, { dateStyle: "medium", timeZone: "UTC" }).format(Date.UTC(year, month - 1, day));
}
