export type Theme = "system" | "light" | "dark";
export const themeKey = "projectbrain.appearance";
export function preference(value: string | null): Theme {
  return value === "light" || value === "dark" ? value : "system";
}
export function resolveTheme(mode: Theme, systemDark: boolean) {
  return mode === "system" ? (systemDark ? "dark" : "light") : mode;
}
