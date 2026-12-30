import type { Session } from "./contracts.ts";

// The development profile has a single identity. Never persist names or contents.
const key = "projectbrain.local.projects.v1";
type Projects = Session["projects"];

export function projectChoice(projects: Projects, raw: string | null) {
  let selected: unknown;
  let hidden = new Set<string>();
  try {
    const saved = JSON.parse(raw ?? "null");
    selected = saved?.selected;
    if (Array.isArray(saved?.hidden))
      hidden = new Set(saved.hidden.filter((id: unknown) => typeof id === "string"));
  } catch {
    // Corrupt browser preferences cannot prevent opening a workspace.
  }
  const visible = projects.filter((p) => !hidden.has(p.id));
  const first = visible.find((p) => p.id === selected) ?? visible[0] ?? projects[0];
  return {
    selected: first?.id,
    hidden: projects.filter((p) => p !== first && hidden.has(p.id)).map((p) => p.id),
  };
}

export function localProjects(projects: Projects) {
  try {
    return projectChoice(projects, localStorage.getItem(key));
  } catch {
    return projectChoice(projects, null);
  }
}

export function rememberProjects(selected: string, hidden: string[]) {
  try {
    localStorage.setItem(key, JSON.stringify({ selected, hidden }));
    return true;
  } catch {
    return false;
  }
}
