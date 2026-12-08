// Light, dark or the system's, chosen in Settings and kept in this browser (#206).
// The inline script in index.html repeats the lookup below to avoid a flash before this loads.
export type ThemeChoice = "system" | "light" | "dark";

export function storedTheme(): ThemeChoice {
  const stored = localStorage.getItem("theme");
  return stored === "light" || stored === "dark" ? stored : "system";
}

const media = () => matchMedia("(prefers-color-scheme: dark)");

export function applyTheme(): void {
  const choice = storedTheme();
  const dark = choice === "system" ? media().matches : choice === "dark";
  document.documentElement.dataset.theme = dark ? "dark" : "light";
}

export function setTheme(choice: ThemeChoice): void {
  if (choice === "system") localStorage.removeItem("theme");
  else localStorage.setItem("theme", choice);
  applyTheme();
}

// Re-applies on a system change; a chosen theme ignores it.
export function startTheme(): void {
  applyTheme();
  media().addEventListener("change", applyTheme);
}
