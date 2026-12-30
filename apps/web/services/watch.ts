import type { Project } from "./contracts.ts";
import { shift } from "./domain.ts";

// Look ahead three calendar days in the project's own time zone.
export function upcoming(p: Project, today: string) {
  const horizon = shift(today, 3);
  const byId = new Map(p.tasks.map((t) => [t.id, t]));
  const risks = new Map(p.assignmentRisks?.map((r) => [r.task, r.reason]));
  return p.tasks
    .filter((t) => t.status !== "Done" && t.date && t.date <= horizon)
    .map((task) => {
      const waiting = task.deps.filter((id) => byId.get(id)?.status !== "Done");
      const reasons = [
        task.status === "Blocked" ? "Blocked" : "",
        !task.owner ? "Unassigned" : "",
        waiting.length ? "Waiting for " + waiting.join(", ") : "",
        risks.get(task.id) ?? "",
      ].filter(Boolean);
      return {
        task,
        reasons,
        when:
          task.date < today
            ? "Overdue"
            : task.date === today
              ? "Due today"
              : "Due " + task.date,
      };
    })
    .sort(
      (a, b) =>
        a.task.date.localeCompare(b.task.date) ||
        b.reasons.length - a.reasons.length ||
        a.task.id.localeCompare(b.task.id),
    );
}

export function changes(before: Project, after: Project) {
  if (
    before.id !== after.id ||
    before.me !== after.me ||
    after.version < before.version
  )
    return "";
  const prior = new Map(before.tasks.map((t) => [t.id, t.status]));
  const blocked = after.tasks.filter(
    (t) => t.status === "Blocked" && prior.get(t.id) !== "Blocked",
  );
  const cleared = after.tasks.filter(
    (t) => t.status !== "Blocked" && prior.get(t.id) === "Blocked",
  );
  const priorRisks = new Map(before.assignmentRisks?.map((r) => [r.task, r.reason]));
  const newRisks = after.assignmentRisks?.filter(
    (r) => priorRisks.get(r.task) !== r.reason,
  );
  const known = new Set(before.findings);
  const fresh =
    after.findings?.filter(
      (f) => !known.has(f) && !f.startsWith("Blocked · "),
    ) ?? [];
  return [
    blocked.length
      ? "New blockers · " + blocked.map((t) => t.id).join(", ")
      : "",
    cleared.length
      ? "No longer marked blocked · " + cleared.map((t) => t.id).join(", ")
      : "",
    newRisks?.length
      ? "Assignment risks · " + newRisks.map((r) => r.task).join(", ")
      : "",
    fresh.length
      ? fresh.length +
        " new inbox " +
        (fresh.length === 1 ? "finding" : "findings")
      : "",
  ]
    .filter(Boolean)
    .join(" · ");
}
