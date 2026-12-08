import i18n from "i18next";
import { initReactI18next } from "react-i18next";
import en from "./locales/en.json";
import esJson from "./locales/es.json";

// Translations are bundled; the language follows the browser unless Settings chose one (ADR-0011).
// Typed as the English file, so `tsc` fails when es.json misses a key.
const es: typeof en = esJson;

const languages = ["en", "es"];

export type LanguageChoice = "browser" | "en" | "es";

export function storedLanguage(): LanguageChoice {
  const stored = localStorage.getItem("language");
  return stored === "en" || stored === "es" ? stored : "browser";
}

// The language chosen in Settings, else the first preferred language we have, else English.
export function detectLanguage(preferred: readonly string[] = navigator.languages): string {
  const stored = storedLanguage();
  if (stored !== "browser") return stored;
  return preferred.map((tag) => tag.slice(0, 2).toLowerCase()).find((lang) => languages.includes(lang)) ?? "en";
}

i18n.on("languageChanged", (lang) => {
  document.documentElement.lang = lang;
});

export function setLanguage(choice: LanguageChoice): void {
  if (choice === "browser") localStorage.removeItem("language");
  else localStorage.setItem("language", choice);
  void i18n.changeLanguage(detectLanguage());
}

void i18n.use(initReactI18next).init({
  resources: { en: { translation: en }, es: { translation: es } },
  lng: detectLanguage(),
  fallbackLng: "en",
  initAsync: false, // translations are bundled: ready before the first render
  interpolation: { escapeValue: false }, // React escapes already
});

export default i18n;
