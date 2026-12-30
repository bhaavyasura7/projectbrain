import type { AnalysisItem, Project, Source, Task } from "./contracts.ts";
import { current, lead, open, refSource } from "./domain.ts";

type Review = {
  project: string;
  actor: string;
  source: string;
  response: { items: AnalysisItem[] };
};
export type Citation = {
  source: Source;
  line: number;
  quote: string;
  origin: string;
};

export function currentSources(p: Project) {
  const latest = new Map<string, Source>();
  for (const s of p.sources) {
    if ((latest.get(s.id)?.revision ?? 0) < s.revision) latest.set(s.id, s);
  }
  return new Map(
    [...latest.values()].filter((s) => s.consent).map((s) => [refSource(s), s]),
  );
}

export function sourceLines(s: Source) {
  return s.text.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/);
}

export function sameLine(s: Source, line: number, quote: string) {
  return Boolean(quote.trim()) && sourceLines(s)[line - 1] === quote;
}

// A complete task breaks the chain. Count each reachable active task once.
export function blockers(p: Project) {
  if (!lead(p)) return [];
  const next = new Map<string, Task[]>();
  for (const t of p.tasks)
    if (t.status !== "Done")
      for (const key of t.deps) {
        if (!next.has(key)) next.set(key, []);
        next.get(key)!.push(t);
      }
  return p.tasks
    .filter((t) => t.status === "Blocked")
    .map((task) => {
      const seen = new Set([task.id]);
      const affected: Task[] = [];
      const queue = [task];
      for (const t of queue)
        for (const child of next.get(t.id) ?? []) {
          if (seen.has(child.id)) continue;
          seen.add(child.id);
          queue.push(child);
          affected.push(child);
        }
      const deadlines = queue
        .map((t) => t.date)
        .filter(Boolean)
        .sort();
      return {
        task,
        affected,
        deadline: deadlines[0] ?? "",
        high: queue.filter((t) => t.priority === "High").length,
      };
    })
    .sort(
      (a, b) =>
        b.high - a.high ||
        b.affected.length - a.affected.length ||
        (a.deadline || "9999").localeCompare(b.deadline || "9999") ||
        a.task.id.localeCompare(b.task.id),
    );
}

export function investigate(p: Project, taskId: string, review?: Review) {
  if (!lead(p)) return null;
  const task = p.tasks.find((t) => t.id === taskId);
  if (!task || task.status !== "Blocked") return null;
  const sources = currentSources(p);
  const citations: Citation[] = [];
  const cite = (ref: string, line: number, quote: string, origin: string) => {
    const source = sources.get(ref);
    if (
      source &&
      sameLine(source, line, quote) &&
      !citations.some((c) => c.source === source && c.line === line)
    )
      citations.push({ source, line, quote, origin });
  };
  let question = "";
  if (
    review?.project === p.id &&
    review.actor === p.me &&
    current(p).role === "Owner"
  ) {
    for (const item of review.response.items) {
      if (item.kind !== "blocker" || item.task !== taskId) continue;
      cite(review.source, item.line, item.quote, "Sarvam");
      if (
        citations.some((c) => c.line === item.line && c.quote === item.quote) &&
        item.question
      )
        question = item.question;
    }
  }
  const mentions = (text: string) =>
    text
      .match(/[A-Za-z0-9_-]+/g)
      ?.some((x) => x.toLowerCase() === taskId.toLowerCase());
  for (const m of p.memoryClaims ?? [])
    if (m.status === "Current" && mentions(m.quote))
      cite(m.source, m.line, m.quote, "Approved memory");
  for (const batch of p.extractions ?? [])
    if (!batch.stale)
      for (const c of batch.candidates) {
        if (
          c.task === taskId &&
          c.kind === "blocker" &&
          !["Rejected", "Stale", "Resolved"].includes(c.status)
        )
          cite(batch.source, c.line, c.quote, "Standup");
      }
  for (const q of p.proposals)
    if (
      q.status === "Applied" &&
      q.task === taskId &&
      q.evidence?.kind === "blocker"
    ) {
      const e = q.evidence;
      cite(
        e.sourceKey + "@" + e.sourceRevision,
        e.line,
        e.quote,
        "Applied proposal",
      );
    }
  const conflict = (p.memoryClaims ?? []).some(
    (c) =>
      c.status === "Contested" && mentions(c.quote) && sources.has(c.source),
  );
  const proposal = p.proposals.find((q) => q.task === taskId && open(q));
  const notes = (p.notes ?? []).filter((n) => n.task === taskId);
  const waiting = notes.find((n) => !n.answer?.trim());
  const answers = notes.filter((n) => n.answer?.trim());
  const candidates = (
    p.allocationOptions?.find((o) => o.id === taskId)?.candidates ?? []
  ).filter(
    (c) =>
      !c.reason &&
      p.members.some(
        (m) => m.id === c.owner && m.active && m.role !== "Observer",
      ),
  );
  // Use only server-evaluated eligibility. A language model cannot select an owner.
  const action = p.policy.paused
    ? "paused"
    : proposal
      ? "review"
      : waiting
        ? "waiting"
        : conflict
          ? "conflict"
          : !task.owner && candidates.length
            ? "delegate"
            : answers.length
              ? "verify"
              : "ask";
  return {
    task,
    action,
    proposal,
    waiting,
    answers,
    candidates,
    conflict,
    citations,
    aiDraft: Boolean(question),
    question:
      question ||
      (task.owner
        ? "What will clear the blocker on " +
          taskId +
          ", and when can we verify the fix?"
        : "Who can take responsibility for " +
          taskId +
          ", what will unblock it, and when can we verify the fix?"),
  } as const;
}
