import { cleanup, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, expect, test, vi } from "vitest";
import App from "./App";
import i18n, { detectLanguage, setLanguage } from "./i18n";

beforeEach(() => {
  localStorage.clear();
  vi.stubGlobal("matchMedia", () => ({ matches: false, addEventListener: () => {} }));
});

afterEach(async () => {
  cleanup();
  vi.unstubAllGlobals();
  localStorage.clear();
  window.history.pushState({}, "", "/");
  await i18n.changeLanguage("en");
});

function openSettings() {
  vi.stubGlobal(
    "fetch",
    vi.fn((path: string) => {
      const body = path === "/api/auth/status" ? { setup_needed: false, signed_in: true } : path === "/api/base-currency" ? { code: "EUR" } : [];
      return Promise.resolve(new Response(JSON.stringify(body)));
    }),
  );
  window.history.pushState({}, "", "/settings");
  render(<App />);
}

test("a stored language wins over the browser's", () => {
  localStorage.setItem("language", "es");
  expect(detectLanguage(["en-US"])).toBe("es");
});

test("an unknown stored language falls back to the browser", () => {
  localStorage.setItem("language", "fr");
  expect(detectLanguage(["es-ES"])).toBe("es");
});

test("setLanguage switches at once and sets <html lang>; browser removes the key", () => {
  setLanguage("es");
  expect(i18n.t("nav.settings")).toBe("Ajustes");
  expect(document.documentElement.lang).toBe("es");
  expect(localStorage.getItem("language")).toBe("es");
  setLanguage("browser");
  expect(localStorage.getItem("language")).toBeNull();
  expect(document.documentElement.lang).toBe(detectLanguage());
});

test("settings shows labelled selects with the stored values", async () => {
  localStorage.setItem("language", "es");
  localStorage.setItem("theme", "dark");
  await i18n.changeLanguage("es");
  openSettings();
  expect(((await screen.findByLabelText("Idioma")) as HTMLSelectElement).value).toBe("es");
  expect((screen.getByLabelText("Tema") as HTMLSelectElement).value).toBe("dark");
});

test("choosing in settings applies at once", async () => {
  openSettings();
  fireEvent.change(await screen.findByLabelText("Theme"), { target: { value: "dark" } });
  expect(document.documentElement.dataset.theme).toBe("dark");
  fireEvent.change(screen.getByLabelText("Language"), { target: { value: "es" } });
  expect(await screen.findByRole("heading", { level: 2, name: "Apariencia" })).toBeTruthy();
  expect(screen.getByLabelText("Idioma")).toBeTruthy();
});
