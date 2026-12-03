import { useEffect, useState } from "react";

/** Colour themes; the tokens for each are at the top of styles.css (`:root[data-theme=...]`). */
export const THEMES = [
  { id: "paper", label: "Paper (light)" },
  { id: "solarized", label: "Solarized (dark)" },
  { id: "latte", label: "Catppuccin Latte (light)" },
  { id: "catppuccin", label: "Catppuccin Mocha (dark)" },
  { id: "ink", label: "Ink (navy)" },
] as const;

export type ThemeId = (typeof THEMES)[number]["id"];

const KEY = "sm-theme";
const isTheme = (v: unknown): v is ThemeId => THEMES.some((t) => t.id === v);

/** The saved theme, else Paper. index.html applies the same value before React loads, so there is no flash. */
export function savedTheme(): ThemeId {
  try {
    const v = localStorage.getItem(KEY);
    if (isTheme(v)) return v;
  } catch {
    /* storage blocked: fall back to the default */
  }
  return "paper";
}

export function useTheme(): [ThemeId, (t: ThemeId) => void] {
  const [theme, setTheme] = useState<ThemeId>(savedTheme);
  useEffect(() => {
    document.documentElement.dataset.theme = theme;
    try {
      localStorage.setItem(KEY, theme);
    } catch {
      /* not saved; still applied for this visit */
    }
  }, [theme]);
  return [theme, setTheme];
}
