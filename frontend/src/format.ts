import i18n from "./i18n";

// Display formats in the UI language (ADR-0011), by default the current one.
// Display only: stored values and the API are unchanged.
// Amounts arrive as decimal strings (ADR-0004) and go to Intl as strings, never through Number,
// so every digit is kept (https://developer.mozilla.org/en-US/docs/Web/JavaScript/Reference/Global_Objects/Intl/NumberFormat/format#parameters).

type Decimal = Intl.StringNumericLiteral;

// Exactly the decimals the API sent: never rounded, never padded.
function digits(value: string) {
  const decimals = value.split(".")[1]?.length ?? 0;
  return { minimumFractionDigits: decimals, maximumFractionDigits: decimals };
}

// The API already sends the currency's minor digits (JPY 0, EUR 2, KWD 3). "-0.00" shows as 0.
export function formatAmount(value: string, currency: string, lang = i18n.language): string {
  return new Intl.NumberFormat(lang, { style: "currency", currency, signDisplay: "negative", ...digits(value) }).format(value as Decimal);
}

// The API's shares are already percentages ("99.3"): the "percent" unit doesn't multiply by 100.
export function formatPercent(value: string, lang = i18n.language): string {
  return new Intl.NumberFormat(lang, { style: "unit", unit: "percent", ...digits(value) }).format(value as Decimal);
}

// A calendar date (YYYY-MM-DD) is built and shown in UTC, so no time zone can shift the day.
export function formatDate(isoDate: string, lang = i18n.language): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  return new Intl.DateTimeFormat(lang, { dateStyle: "medium", timeZone: "UTC" }).format(Date.UTC(year, month - 1, day));
}
