import "i18next";
import type en from "./locales/en.json";

// Types translation keys from the English file (https://www.i18next.com/overview/typescript).
declare module "i18next" {
  interface CustomTypeOptions {
    resources: { translation: typeof en };
  }
}
