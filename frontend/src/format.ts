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

// A change to an amount: always signed ("+$20.00", "-$45.00"), so it can't be read as a balance.
export function formatChange(value: string, currency: string, lang = i18n.language): string {
  return new Intl.NumberFormat(lang, { style: "currency", currency, signDisplay: "exceptZero", ...digits(value) }).format(value as Decimal);
}

// The API's shares are already percentages ("99.3"): the "percent" unit doesn't multiply by 100.
export function formatPercent(value: string, lang = i18n.language): string {
  return new Intl.NumberFormat(lang, { style: "unit", unit: "percent", ...digits(value) }).format(value as Decimal);
}

// A plain decimal, such as an exchange rate.
export function formatNumber(value: string, lang = i18n.language): string {
  return new Intl.NumberFormat(lang, digits(value)).format(value as Decimal);
}

export type Parsed = { value: string } | { error: "amount.wrongSeparator" | "amount.noThousands" | "amount.invalid" };

// A typed amount or rate: optional "-", digits, then optionally the language's decimal separator
// and digits (ADR-0011). Returns the decimal string the API takes ("1234.56"), or why it isn't one.
// The other separator before exactly 3 digits reads as thousands ("12,500" in English); elsewhere
// it is the wrong decimal separator ("1234,56" in English).
export function parseAmount(input: string, lang = i18n.language): Parsed {
  const text = input.trim();
  const [decimal, other] = lang === "es" ? [",", "."] : [".", ","];
  const match = new RegExp(`^(-?\\d+)(?:\\${decimal}(\\d+))?$`).exec(text);
  if (match) return { value: match[2] === undefined ? match[1] : `${match[1]}.${match[2]}` };
  if (new RegExp(`\\d\\${other}\\d{3}(?!\\d)`).test(text)) return { error: "amount.noThousands" };
  if (new RegExp(`^-?\\d+\\${other}\\d+$`).test(text)) return { error: "amount.wrongSeparator" };
  return { error: "amount.invalid" };
}

// The API's decimal string as the user types it back: parseAmount's input ("20,00" in Spanish).
export function amountInput(value: string, lang = i18n.language): string {
  return lang === "es" ? value.replace(".", ",") : value;
}

// A calendar date (YYYY-MM-DD) is built and shown in UTC, so no time zone can shift the day.
export function formatDate(isoDate: string, lang = i18n.language): string {
  const [year, month, day] = isoDate.split("-").map(Number);
  return new Intl.DateTimeFormat(lang, { dateStyle: "medium", timeZone: "UTC" }).format(Date.UTC(year, month - 1, day));
}

// Adds decimal strings exactly, as whole numbers of their smallest digit (ADR-0004), never through Number.
// The total keeps the most decimals any value has ("0.125" + "0.005" = "0.130").
export function addAmounts(values: string[]): string {
  const decimals = Math.max(0, ...values.map((value) => value.split(".")[1]?.length ?? 0));
  const scale = 10n ** BigInt(decimals);
  const total = values.reduce((sum, value) => {
    const [whole, fraction = ""] = value.replace("-", "").split(".");
    const units = BigInt(whole) * scale + BigInt(fraction.padEnd(decimals, "0") || "0");
    return sum + (value.startsWith("-") ? -units : units);
  }, 0n);
  const size = total < 0n ? -total : total;
  const fraction = decimals ? `.${(size % scale).toString().padStart(decimals, "0")}` : "";
  return `${total < 0n ? "-" : ""}${size / scale}${fraction}`;
}
