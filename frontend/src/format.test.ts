import { afterEach, expect, test, vi } from "vitest";
import { addAmounts, amountInput, formatAmount, formatChange, formatDate, formatNumber, formatPercent, parseAmount } from "./format";

// Gap totals on the Month close page (#159): exact, whatever the currency's decimals.
test.each([
  [["-150.00", "-34.20"], "-184.20"],
  [["10.00", "-10.00"], "0.00"],
  [["1200", "-200"], "1000"], // JPY, no decimals
  [["0.125", "0.005"], "0.130"], // KWD, 3 decimals kept
  [["9007199254740.99", "0.01"], "9007199254741.00"], // past what a float holds exactly
  [["-0.05", "0.10"], "0.05"],
  [["-0.10", "0.05"], "-0.05"],
  [["12.45"], "12.45"],
])("adds %j to %s", (values, total) => {
  expect(addAmounts(values)).toBe(total);
});

// Exchange rates (#43 addendum): plain decimals, exactly the API's digits.
test.each([
  ["0.92", "0.92", "0,92"],
  ["0.9200", "0.9200", "0,9200"],
  ["1.083456", "1.083456", "1,083456"],
  ["160", "160", "160"],
  ["1234.5", "1,234.5", "1234,5"],
  ["12345.678901", "12,345.678901", "12.345,678901"],
])("number %s", (value, en, es) => {
  expect(formatNumber(value, "en")).toBe(en);
  expect(formatNumber(value, "es")).toBe(es);
});

// Typed amounts and rates (#43 plan): only the language's decimal separator, no thousands separators.
const ok = (value: string) => ({ value });
const wrongSeparator = { error: "amount.wrongSeparator" };
const noThousands = { error: "amount.noThousands" };
const invalid = { error: "amount.invalid" };

test.each([
  ["1234.56", ok("1234.56"), wrongSeparator],
  ["1234,56", wrongSeparator, ok("1234.56")],
  ["1234", ok("1234"), ok("1234")],
  ["12,500", noThousands, ok("12.500")],
  ["12.500", ok("12.500"), noThousands],
  ["1,234.56", noThousands, invalid],
  ["1.234,56", invalid, noThousands],
  ["-50.25", ok("-50.25"), wrongSeparator],
  ["-50,25", wrongSeparator, ok("-50.25")],
  [" 12.5 ", ok("12.5"), wrongSeparator],
  ["0.92", ok("0.92"), wrongSeparator],
  ["1,083456", wrongSeparator, ok("1.083456")],
  [".5", invalid, invalid],
  ["5.", invalid, invalid],
  ["+5", invalid, invalid],
  ["1.2.3", invalid, invalid],
  ["abc", invalid, invalid],
  ["1e3", invalid, invalid],
])("typed %j", (input, en, es) => {
  expect(parseAmount(input, "en")).toEqual(en);
  expect(parseAmount(input, "es")).toEqual(es);
});

// Cases approved in #42's plan. Values come from Node's ICU; "·" stands for a non-breaking space.
const nbsp = (s: string) => s.replaceAll("·", "\u00a0");

test.each([
  ["200000.00", "EUR", "€200,000.00", "200.000,00·€"],
  ["123456789012.34", "EUR", "€123,456,789,012.34", "123.456.789.012,34·€"],
  ["1234.56", "EUR", "€1,234.56", "1234,56·€"], // Spanish style doesn't group 4 digits
  ["12345.67", "EUR", "€12,345.67", "12.345,67·€"],
  ["-1500.50", "USD", "-$1,500.50", "-1500,50·US$"],
  ["0.00", "EUR", "€0.00", "0,00·€"],
  ["-0.00", "EUR", "€0.00", "0,00·€"], // never "-0"
  ["1500", "JPY", "¥1,500", "1500·JPY"], // 0 minor digits
  ["1.234", "KWD", "KWD·1.234", "1,234·KWD"], // 3 minor digits
  ["0.01", "EUR", "€0.01", "0,01·€"],
  // The API sends ISO 4217 minor digits; some differ from the browser's, which must not round them.
  ["1234.56", "HUF", "HUF·1,234.56", "1234,56·HUF"],
  ["0.40", "PKR", "PKR·0.40", "0,40·PKR"],
  ["123.456", "IQD", "IQD·123.456", "123,456·IQD"],
])("amount %s %s", (value, currency, en, es) => {
  expect(formatAmount(value, currency, "en")).toBe(nbsp(en));
  expect(formatAmount(value, currency, "es")).toBe(nbsp(es));
});

test("an amount goes back into a form as the language types it, and parses to the same value", () => {
  expect(amountInput("1234.56", "en")).toBe("1234.56");
  expect(amountInput("1234.56", "es")).toBe("1234,56");
  expect(amountInput("-5", "es")).toBe("-5");
  expect(parseAmount(amountInput("1234.56", "es"), "es")).toEqual({ value: "1234.56" });
});

test("a change is always signed, except zero", () => {
  expect(formatChange("20.00", "USD", "en")).toBe("+$20.00");
  expect(formatChange("-45.00", "USD", "en")).toBe("-$45.00");
  expect(formatChange("0.00", "EUR", "en")).toBe("€0.00");
  expect(formatChange("20.00", "EUR", "es")).toBe(nbsp("+20,00·€"));
});

test("an amount beyond a float's precision stays exact", () => {
  expect(formatAmount("9007199254740993.01", "EUR", "en")).toBe("€9,007,199,254,740,993.01");
});

test.each([
  ["99.3", "99.3%", "99,3·%"],
  ["60.0", "60.0%", "60,0·%"], // the API's one decimal is kept
  ["0", "0%", "0·%"],
  ["100", "100%", "100·%"],
])("percent %s", (value, en, es) => {
  expect(formatPercent(value, "en")).toBe(nbsp(en));
  expect(formatPercent(value, "es")).toBe(nbsp(es));
});

test("a leap day", () => {
  expect(formatDate("2024-02-29", "en")).toBe("Feb 29, 2024");
  expect(formatDate("2024-02-29", "es")).toBe("29 feb 2024");
});

afterEach(() => {
  vi.unstubAllEnvs();
});

test.each(["America/Los_Angeles", "Pacific/Kiritimati"])("a date doesn't shift a day in %s", (tz) => {
  vi.stubEnv("TZ", tz); // sets process.env.TZ, which Node applies at once
  expect(formatDate("2026-01-01", "en")).toBe("Jan 1, 2026");
  expect(formatDate("2026-01-01", "es")).toBe("1 ene 2026");
});
