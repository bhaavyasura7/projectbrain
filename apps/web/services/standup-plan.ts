import type {
  ExtractionCandidate,
  Project,
  Proposal,
  Source,
  Task,
} from "./contracts.ts";
import {
  currentSources,
  investigate,
  sameLine,
  sourceLines,
} from "./blockers.ts";
import { lead, open, refSource } from "./domain.ts";

type Step =
  | "review"
  | "proposal"
  | "wait"
  | "resolve"
  | "delegate"
  | "verify"
  | "inspect"
  | "conflict"
  | "ask"
  | "paused";
export type PlanItem = {
  source: Source;
  candidate: ExtractionCandidate;
  task: Task;
  proposal?: Proposal;
  step: Step;
  applied: boolean;
};

function linked(q: Proposal, c: ExtractionCandidate, source: Source) {
  const e = q.evidence;
  return (
    q.task === c.task &&
    q.expected === c.taskRevision &&
    e?.candidateId === c.id &&
    e.kind === c.kind &&
    e.sourceKey === source.id &&
    e.sourceRevision === source.revision &&
    e.line === c.line &&
    e.start === c.start &&
    e.end === c.end &&
    e.quote === c.quote
  );
}

// Rebuild from the current project instead of carrying a writable plan between revisions.
export function standupPlan(p: Project): PlanItem[] {
  if (!lead(p)) return [];
  const sources = currentSources(p);
  const tasks = new Map(p.tasks.map((t) => [t.id, t]));
  const items: PlanItem[] = [];
  const byCandidate = new Map<string, Proposal[]>();
  const pending = new Map<string, Proposal>();
  for (const q of p.proposals) {
    const id = q.evidence?.candidateId;
    if (id) {
      const linkedProposals = byCandidate.get(id) ?? [];
      linkedProposals.push(q);
      byCandidate.set(id, linkedProposals);
    }
    if (open(q) && !pending.has(q.task)) pending.set(q.task, q);
  }
  for (const batch of p.extractions ?? []) {
    const source = sources.get(batch.source);
    if (!source || batch.stale) continue;
    const lines = sourceLines(source);
    for (const candidate of batch.candidates) {
      const task = candidate.task && tasks.get(candidate.task);
      if (
        !task ||
        task.status === "Done" ||
        ["Rejected", "Resolved"].includes(candidate.status) ||
        !candidate.quote.trim() ||
        lines[candidate.line - 1] !== candidate.quote
      )
        continue;
      const related = (byCandidate.get(candidate.id) ?? []).filter((q) =>
        linked(q, candidate, source),
      );
      // Applying the status proposal advances the task once and marks its candidate stale.
      // Only that exact transition is safe to follow to the next step.
      const applied = related.some(
        (q) =>
          q.status === "Applied" &&
          q.patch.status === task.status &&
          task.revision === q.expected + 1,
      );
      if (
        !applied &&
        (candidate.status === "Stale" ||
          candidate.taskRevision !== task.revision)
      )
        continue;
      if (candidate.status === "Proposed" && !related.some(open) && !applied)
        continue;
      const proposal = related.find(open) ?? pending.get(task.id);
      const step: Step = p.policy.paused
        ? "paused"
        : proposal
          ? "proposal"
          : ["Pending review", "Needs clarification"].includes(
                candidate.status,
              ) && !applied
            ? "review"
            : candidate.status === "Committed"
              ? "resolve"
              : task.status === "In review"
                ? "verify"
                : "inspect";
      items.push({ source, candidate, task, step, proposal, applied });
    }
  }
  return items.sort(
    (a, b) =>
      Number(b.task.priority === "High") - Number(a.task.priority === "High") ||
      (a.task.date || "9999").localeCompare(b.task.date || "9999") ||
      a.candidate.line - b.candidate.line,
  );
}

export function contextFor(
  p: Project,
  item: PlanItem,
  review?: Parameters<typeof investigate>[2],
) {
  const { task, candidate, source } = item;
  const current = currentSources(p);
  const memory = (p.memoryClaims ?? []).filter((c) => {
    const s = current.get(c.source);
    return (
      (c.status === "Current" || c.status === "Contested") &&
      s &&
      sameLine(s, c.line, c.quote) &&
      ((c.source === refSource(source) && c.line === candidate.line) ||
        [c.subject, c.value, c.quote].some((text) =>
          text
            .match(/[\w-]+/g)
            ?.some((word) => word.toLowerCase() === task.id.toLowerCase()),
        ))
    );
  });
  const children = new Map<string, Task[]>();
  for (const child of p.tasks)
    if (child.status !== "Done")
      for (const dep of child.deps) {
        const list = children.get(dep) ?? [];
        list.push(child);
        children.set(dep, list);
      }
  const seen = new Set([task.id]),
    chain = [task];
  for (const t of chain)
    for (const child of children.get(t.id) ?? []) {
      if (!seen.has(child.id)) {
        seen.add(child.id);
        chain.push(child);
      }
    }
  const affected = chain
    .slice(1)
    .sort((a, b) => (a.date || "9999").localeCompare(b.date || "9999"));
  const eligible = (
    p.allocationOptions?.find((o) => o.id === task.id)?.candidates ?? []
  ).filter(
    (c) =>
      !c.reason &&
      p.members.some(
        (m) => m.active && m.id === c.owner && m.role !== "Observer",
      ),
  );
  const matchingReview =
    review?.source === refSource(source)
      ? {
          ...review,
          response: {
            items: review.response.items.filter(
              (i) => i.line === candidate.line && i.quote === candidate.quote,
            ),
          },
        }
      : undefined;
  const investigation = investigate(p, task.id, matchingReview);
  const checks = p.verification
    ?.find((v) => v.task === task.id && v.revision === task.revision)
    ?.checks.filter((c) => !c.passed);
  let step = item.step;
  if (step === "inspect" && investigation) {
    step =
      investigation.action === "waiting"
        ? "wait"
        : investigation.action === "review"
          ? "proposal"
          : investigation.action;
  } else if (
    step === "inspect" &&
    !task.owner &&
    eligible.length &&
    candidate.status === "Recorded" &&
    candidate.kind === "planned"
  )
    step = "delegate";
  if (
    memory.some((c) => c.status === "Contested") &&
    step !== "paused" &&
    step !== "wait"
  )
    step = "conflict";
  return { step, memory, affected, eligible, checks, investigation };
}
