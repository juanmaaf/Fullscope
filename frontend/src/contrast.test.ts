import { expect, test } from "vitest";
import css from "./app.css?raw";

// WCAG 2 contrast (https://www.w3.org/TR/WCAG22/#dfn-contrast-ratio) of every text colour
// on both backgrounds, read from app.css so a palette change can't skip the check.

function colors(block: string): Record<string, string> {
  return Object.fromEntries([...block.matchAll(/--color-([\w-]+):\s*(#[0-9a-f]{6})/gi)].map((m) => [m[1], m[2]]));
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5].map((i) => {
    const c = parseInt(hex.slice(i, i + 2), 16) / 255;
    return c <= 0.04045 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4;
  });
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}

function ratio(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const [light, dark] = css.split("@media (prefers-color-scheme: dark)").map(colors);
const texts = ["text", "muted", "accent", "liability", "warning", "danger"];

test.each([
  ["light", light],
  ["dark", dark],
])("%s text colours reach 4.5:1 on bg and surface", (_, theme) => {
  for (const text of texts) {
    for (const background of ["bg", "surface"]) {
      expect(ratio(theme[text], theme[background]), `${text} on ${background}`).toBeGreaterThanOrEqual(4.5);
    }
  }
  // Primary buttons: bg-coloured text on the accent.
  expect(ratio(theme.bg, theme.accent), "bg on accent").toBeGreaterThanOrEqual(4.5);
});

// Allocation bars against their track: WCAG's 3:1 for graphics (https://www.w3.org/TR/WCAG22/#non-text-contrast).
test.each([
  ["light", light],
  ["dark", dark],
])("%s allocation bars reach 3:1 on the track", (_, theme) => {
  for (const bar of ["text", "liability"]) {
    expect(ratio(theme[bar], theme.track), `${bar} on track`).toBeGreaterThanOrEqual(3);
  }
});

test("both themes define the same tokens", () => {
  expect(Object.keys(dark).sort()).toEqual(Object.keys(light).sort());
});
