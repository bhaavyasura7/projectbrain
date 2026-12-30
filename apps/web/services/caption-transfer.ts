import type { Command, Project, WorkspaceService } from "./contracts.ts";
import { lead } from "./domain.ts";

// A meeting can outlast many unrelated project edits. Refresh only for a
// one-time append. The API still checks this version inside its transaction.
export async function captionVersion(
  service: Pick<WorkspaceService, "load">,
  project: Project,
  command: Command,
  isCurrent: () => boolean,
) {
  if (
    command.type !== "meetings" || !command.queueExtraction ||
    !command.source.consent || command.source.revision !== 0 ||
    command.source.author !== project.me || !lead(project) || project.policy.paused
  ) throw Error("Review the transcript and permissions before saving.");
  const latest = await service.load(project.id);
  if (
    !isCurrent() || latest.id !== project.id || latest.me !== project.me ||
    latest.zone !== project.zone || latest.version < project.version ||
    !lead(latest) || latest.policy.paused
  ) throw Error("Workspace or permissions changed. Review the draft.");
  if (latest.sources.some((source) => source.id === command.source.id))
    throw Error("This transcript ID already exists. Check Source history.");
  return latest.version;
}
