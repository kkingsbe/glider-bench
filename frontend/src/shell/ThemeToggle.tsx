import { useState } from "react";
import { setTheme, theme as currentTheme } from "../lib/theme";

const SUN = (
  <svg viewBox="0 0 16 16" aria-hidden="true">
    <circle cx="8" cy="8" r="3" />
    <path d="M8 1.5v1.8M8 12.7v1.8M1.5 8h1.8M12.7 8h1.8M3.4 3.4l1.3 1.3M11.3 11.3l1.3 1.3M3.4 12.6l1.3-1.3M11.3 4.7l1.3-1.3" />
  </svg>
);
const MOON = (
  <svg viewBox="0 0 16 16" aria-hidden="true">
    <path d="M13.5 9.6A5.8 5.8 0 0 1 6.4 2.5a5.8 5.8 0 1 0 7.1 7.1z" />
  </svg>
);

export function ThemeToggle() {
  const [theme, setState] = useState(currentTheme);
  const light = theme === "light";
  return (
    <button
      id="theme-toggle"
      className="btn quiet icon-btn"
      type="button"
      aria-label={light ? "Switch to dark theme" : "Switch to light theme"}
      title={light ? "Dark theme" : "Light print theme"}
      onClick={() => {
        const next = currentTheme() === "light" ? "dark" : "light";
        setTheme(next);
        setState(next);
      }}
    >
      {light ? MOON : SUN}
    </button>
  );
}
