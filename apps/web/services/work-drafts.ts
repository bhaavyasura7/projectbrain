import { currentSources, sourceLines, sameLine } from "./blockers.ts";
import { lead } from "./domain.ts";
import type { Project, ExtractionCandidate } from "./contracts.ts";

export function workDrafts(p: Project, filter = "") {
  if (!lead(p)) return [];
  const sources = currentSources(p);
  return (p.extractions ?? []).flatMap((batch) => {
    const source = sources.get(batch.source);
    if (!source || batch.stale || (filter && filter !== batch.source))
      return [];
    const lines = sourceLines(source);
    return batch.candidates.flatMap((candidate) =>
      candidate.suggestedTitle &&
      candidate.reviewHash &&
      !candidate.task &&
      candidate.actions?.includes("draft") &&
      lines[candidate.line - 1] === candidate.quote
        ? [{ candidate, source: batch.source, title: candidate.suggestedTitle }]
        : [],
    );
  });
}

const words = (s: string) =>
  s.toLowerCase().match(/[\p{L}\p{N}\p{M}_]+/gu) ?? [];
const ignored = new Set([
  "the",
  "and",
  "for",
  "from",
  "with",
  "will",
  "this",
  "that",
  "build",
  "implement",
  "create",
  "update",
  "add",
  "fix",
]);

export function draftContext(
  p: Project,
  title: string,
  candidate: ExtractionCandidate,
) {
  const terms = new Set(
    words(title).filter((w) => w.length >= 3 && !ignored.has(w)),
  );
  const matches = (s: string) =>
    [...new Set(words(s))].filter((t) => terms.has(t)).length;
  const normalized = words(title).join(" ");
  const duplicate = p.tasks.find(
    (t) => normalized && words(t.title).join(" ") === normalized,
  );
  const related = p.tasks
    .map((task) => ({ task, score: matches(task.title) }))
    .filter((x) => x.score && x.task !== duplicate)
    .sort((a, b) => b.score - a.score)
    .slice(0, 3);
  const current = currentSources(p);
  const claims = (p.memoryClaims ?? [])
    .filter((c) => {
      const source = current.get(c.source);
      return (
        source &&
        ["Current", "Contested"].includes(c.status) &&
        sameLine(source, c.line, c.quote) &&
        matches(c.subject + " " + c.value) > 0
      );
    })
    .sort(
      (a, b) =>
        Number(b.status === "Contested") - Number(a.status === "Contested"),
    )
    .slice(0, 4);
  const dates = related.filter(
    ({ task }) =>
      task.date &&
      candidate.due &&
      task.date > candidate.due &&
      task.status !== "Done",
  );
  return { duplicate, related, claims, dates };
}
