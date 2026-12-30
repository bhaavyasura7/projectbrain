/**
 * B32 Read-only VS Code extension helper for ProjectBrain tasks and approved ADRs.
 * Issues strictly GET requests against the configured project snapshot.
 */
async function fetchReadOnlySnapshot(apiOrigin, projectId, sessionCookie = "") {
  if (!apiOrigin || !projectId) {
    throw new Error("Configure projectbrain.apiOrigin and projectbrain.projectId");
  }
  const base = String(apiOrigin).replace(/\/$/, "");
  const url = `${base}/projects/${encodeURIComponent(projectId)}`;
  const headers = sessionCookie ? { Cookie: `pb_session=${sessionCookie}` } : {};
  const response = await fetch(url, { method: "GET", headers });
  if (!response.ok) {
    throw new Error(`ProjectBrain read-only fetch failed (${response.status})`);
  }
  const snapshot = await response.json();
  return {
    tasks: (snapshot.tasks || []).map((t) => ({
      id: t.id,
      label: `${t.id} · ${t.title}`,
      description: `${t.status}${t.date ? " · due " + t.date : ""}`,
    })),
    adrs: (snapshot.artifacts || [])
      .filter((a) => a.kind === "ADR" && a.approved)
      .map((a) => ({
        id: a.id,
        label: `${a.id}@${a.revision} · ${a.title}`,
        description: a.alternatives || "Approved",
      })),
  };
}

function activate(context) {
  let vscode;
  try {
    vscode = require("vscode");
  } catch {
    return;
  }
  const emitter = new vscode.EventEmitter();
  const load = async (kind) => {
    const cfg = vscode.workspace.getConfiguration("projectbrain");
    try {
      const view = await fetchReadOnlySnapshot(cfg.get("apiOrigin"), cfg.get("projectId"));
      return (kind === "tasks" ? view.tasks : view.adrs).map(
        (item) => new vscode.TreeItem(`${item.label} (${item.description})`),
      );
    } catch {
      return [new vscode.TreeItem("Unavailable · check configuration and sign-in")];
    }
  };
  vscode.window.registerTreeDataProvider("projectbrainTasks", {
    onDidChangeTreeData: emitter.event,
    getTreeItem: (e) => e,
    getChildren: () => load("tasks"),
  });
  vscode.window.registerTreeDataProvider("projectbrainAdrs", {
    onDidChangeTreeData: emitter.event,
    getTreeItem: (e) => e,
    getChildren: () => load("adrs"),
  });
  void context;
}

module.exports = { fetchReadOnlySnapshot, activate };
