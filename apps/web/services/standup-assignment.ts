import type { Command, Project } from "./contracts.ts";
import type { PlanItem } from "./standup-plan.ts";
import { speakerId } from "./transcript.ts";

export function assignmentSuggestion(p: Project, item: PlanItem) {
  const { task, candidate } = item;
  const recorded = p.commitments?.find((c) => c.id === candidate.id && c.status === "Open");
  const options = p.allocationOptions?.find((o) => o.id === task.id)?.candidates ?? [];
  const members = p.members.filter((m) => m.active && m.role !== "Observer");
  const eligible = members.filter((m) => options.some((o) => o.owner === m.id && !o.reason));
  const speaker = candidate.speaker?.trim() || "";
  // A speaker reporting someone else's plan is not volunteering for it.
  const firstPerson = /\bI(?:['’]ll| will| promise| commit)\b|నేను|చేస్తాను/i.test(candidate.quote);
  const suggested = recorded?.owner || (
    firstPerson && !/^(unknown|speaker\s*\d*|\?)$/i.test(speaker)
      ? speakerId(p, speaker) : ""
  );
  const due = recorded?.due || candidate.due || task.date;
  const exclusions = options.filter((o) => o.reason && members.some((m) => m.id === o.owner));
  const reason =
    !p.standupAssignments ? "Standup assignments require an updated API and a project lead." :
    p.policy.paused ? "Automation is paused." :
    task.owner || item.proposal ? "There is already an owner or a proposal for this task." :
    task.revision !== candidate.taskRevision ? "Review the updated task first." :
    candidate.condition || recorded?.condition ? "This promise is conditional. Clarify it before assigning work." :
    !task.date || !task.start ? "Set a start and due date on the task first." :
    due !== task.date ? "The commitment and task deadlines differ. Review the schedule first." :
    !recorded && (!candidate.actions?.includes("commit") || !candidate.reviewHash)
      ? "Review the statement before proposing an assignment." :
    suggested && !eligible.some((m) => m.id === suggested)
      ? exclusions.find((o) => o.owner === suggested)?.reason || "The named person has no verified capacity." :
    !eligible.length ? "No verified teammate can take this task within its schedule." : "";
  return { recorded, eligible, suggested, due, reason, exclusions };
}

export function assignmentCommand(
  p: Project, item: PlanItem, owner: string, confirmed: boolean,
): Command | undefined {
  const { candidate, task } = item;
  const { recorded, eligible, due, reason } = assignmentSuggestion(p, item);
  if (!confirmed || reason || !eligible.some((m) => m.id === owner)) return;
  if (recorded) {
    if (owner !== recorded.owner) return;
    return { type: "delegations", id: task.id, owner, commitment: candidate.id };
  }
  return {
    type: "candidateReview", action: "commit", id: candidate.id,
    revision: candidate.reviewRevision ?? 0, hash: candidate.reviewHash!,
    note: "Confirmed the person and due date against the standup statement.",
    owner, due, proposeAssignment: true,
  };
}
