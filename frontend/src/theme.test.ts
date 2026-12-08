import { afterEach, beforeEach, expect, test, vi } from "vitest";
import { applyTheme, setTheme, startTheme } from "./theme";

let systemDark = false;
let listeners: Array<() => void> = [];

beforeEach(() => {
  systemDark = false;
  listeners = [];
  localStorage.clear();
  document.documentElement.removeAttribute("data-theme");
  vi.stubGlobal("matchMedia", () => ({
    get matches() {
      return systemDark;
    },
    addEventListener: (_: string, fn: () => void) => listeners.push(fn),
  }));
});

afterEach(() => vi.unstubAllGlobals());

const theme = () => document.documentElement.dataset.theme;

test("setTheme dark sets the attribute and stores it", () => {
  setTheme("dark");
  expect(theme()).toBe("dark");
  expect(localStorage.getItem("theme")).toBe("dark");
});

test("setTheme light wins over a dark system", () => {
  systemDark = true;
  setTheme("light");
  expect(theme()).toBe("light");
});

test("system follows the media query, live", () => {
  systemDark = true;
  startTheme();
  setTheme("system");
  expect(theme()).toBe("dark");
  expect(localStorage.getItem("theme")).toBeNull();
  systemDark = false;
  listeners.forEach((fn) => fn());
  expect(theme()).toBe("light");
});

test("a system change is ignored while a theme is chosen", () => {
  startTheme();
  setTheme("light");
  systemDark = true;
  listeners.forEach((fn) => fn());
  expect(theme()).toBe("light");
});

test("applyTheme uses the stored choice at startup; no key means system", () => {
  localStorage.setItem("theme", "dark");
  applyTheme();
  expect(theme()).toBe("dark");
  localStorage.clear();
  systemDark = true;
  applyTheme();
  expect(theme()).toBe("dark");
});

test("an unknown stored value means system", () => {
  localStorage.setItem("theme", "purple");
  applyTheme();
  expect(theme()).toBe("light");
});
