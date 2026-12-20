export type Theme = "light" | "dark";

export const theme = (): Theme =>
  document.documentElement.dataset.theme === "light" ? "light" : "dark";

/** Applies and persists the theme, then tells legacy charts via a `themechange` event. */
export function setTheme(next: Theme): void {
  if (next === "light") document.documentElement.dataset.theme = "light";
  else delete document.documentElement.dataset.theme;
  try {
    localStorage.setItem("mc-theme", next);
  } catch {
    /* private mode */
  }
  window.dispatchEvent(new CustomEvent("themechange", { detail: { theme: next } }));
}
