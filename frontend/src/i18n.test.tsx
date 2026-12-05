import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, test, vi } from "vitest";
import App from "./App";
import i18n, { detectLanguage } from "./i18n";

afterEach(async () => {
  cleanup();
  vi.unstubAllGlobals();
  await i18n.changeLanguage("en");
});

test("picks the first preferred language we have, else English", () => {
  expect(detectLanguage(["es-ES", "en-US"])).toBe("es");
  expect(detectLanguage(["fr-FR", "en-GB"])).toBe("en");
  expect(detectLanguage(["fr"])).toBe("en");
  expect(detectLanguage([])).toBe("en");
});

test("a Spanish browser gets the sign-in screen in Spanish", async () => {
  vi.stubGlobal("navigator", { ...navigator, languages: ["es-ES"] });
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response(JSON.stringify({ setup_needed: false, signed_in: false })))),
  );
  await i18n.changeLanguage(detectLanguage());
  render(<App />);
  expect(await screen.findByRole("heading", { name: "Iniciar sesión" })).toBeTruthy();
  expect(screen.getByLabelText("Contraseña")).toBeTruthy();
  expect(document.documentElement.lang).toBe("es");
});

test("a Spanish browser gets the setup screen in Spanish", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(() => Promise.resolve(new Response(JSON.stringify({ setup_needed: true, signed_in: false })))),
  );
  await i18n.changeLanguage("es");
  render(<App />);
  expect(await screen.findByRole("heading", { level: 1, name: "Crea tu cuenta" })).toBeTruthy();
  expect(screen.getByLabelText("Código de configuración")).toBeTruthy();
  expect(screen.getByText(/Cada arranque registra un código nuevo/)).toBeTruthy();
});
