import { afterEach, expect, test, vi } from "vitest";
import { formatAmount, formatDate, formatPercent } from "./format";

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
