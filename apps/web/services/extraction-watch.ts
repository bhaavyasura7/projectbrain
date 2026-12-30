import type { Project } from "./contracts.ts";

export function pendingExtractions(project: Project) {
  return (project.jobs || []).filter(
    (job) => job.source === "source.extract" &&
      (job.status === "Queued" || job.status === "Running"),
  ).map(job => job.id).sort().join(",");
}

// Only update job results for the same workspace revision. An unrelated edit
// should never silently replace a reviewer's working snapshot.
export async function watchExtractions(
  project: Project,
  signal: AbortSignal,
  load: () => Promise<Project>,
  publish: (next: Project) => void,
  delay = 2000,
) {
  const pending = pendingExtractions(project);
  if (!pending) return;
  // The local model alone can take up to 40 seconds before rule fallback.
  for (let attempt = 0; attempt < 35 && !signal.aborted; attempt++) {
    await new Promise<void>((resolve) => {
      const finish = () => {
        clearTimeout(timer);
        signal.removeEventListener("abort", finish);
        resolve();
      };
      const timer = setTimeout(finish, delay);
      signal.addEventListener("abort", finish, { once: true });
    });
    if (signal.aborted) return;
    const next = await load();
    if (signal.aborted || next.id !== project.id || next.me !== project.me) return;
    if (next.version !== project.version) return "changed";
    if (pendingExtractions(next) !== pending) {
      publish(next);
      return;
    }
  }
  if (!signal.aborted) return "timeout";
}
