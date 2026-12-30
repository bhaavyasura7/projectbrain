import type { Project, Task } from "./contracts.ts";
import { blockers, currentSources, investigate, sameLine } from "./blockers.ts";
import { latest, ref, lead, open } from "./domain.ts";

export type Hit = {
  kind: "task" | "source" | "artifact";
  key: string;
  claim?: string;
  title: string;
  text: string;
  label: string;
};
export type Brief = {
  hits: Hit[];
  mode: "persistent" | "hybrid" | "offline" | "paused" | "keyword" | "limit";
};
type Embed = (
  input: string[],
) => Promise<number[][] | { similarities: number[] }>;

function records(p: Project) {
  // Search the exact applied blocker line, even when the task title omits the cause.
  const sources = currentSources(p);
  const causes = new Map<string, string>();
  for (const q of p.proposals) {
    const e = q.evidence;
    if (q.status !== "Applied" || e?.kind !== "blocker") continue;
    const source = sources.get(e.sourceKey + "@" + e.sourceRevision);
    if (source && sameLine(source, e.line, e.quote))
      causes.set(q.task, e.quote);
  }
  const rows: Hit[] = p.tasks.map((t) => ({
    kind: "task",
    key: t.id,
    title: t.id + " · " + t.title,
    text: [
      t.status,
      p.members.find((m) => m.id === t.owner)?.name || "Unassigned",
      t.date && "Due " + t.date,
      t.criteria,
      t.status === "Blocked" && causes.get(t.id),
    ]
      .filter(Boolean)
      .join(" · "),
    label: "Task · r" + t.revision,
  }));
  for (const c of p.memoryClaims ?? []) {
    const s = sources.get(c.source);
    if (c.status === "Current" && s && sameLine(s, c.line, c.quote))
      rows.push({
        kind: "source",
        key: c.source,
        claim: c.id,
        title: c.subject,
        text: c.value + " · " + c.quote,
        label: c.source + " · line " + c.line,
      });
  }
  const superseded = new Set(
    p.artifacts.filter((a) => a.approved).map((a) => a.supersedes),
  );
  for (const a of latest(p.artifacts, true)) {
    if (superseded.has(ref(a)) || a.kind === "Claim") continue;
    rows.push({
      kind: "artifact",
      key: ref(a),
      title: a.title,
      text: a.body,
      label: a.kind + " · " + ref(a),
    });
  }
  return rows;
}

const filler = new Set(
  "a an and are by for from how i in is it me of on our show the this to what which who why will with s".split(
    " ",
  ),
);
function tokens(text: string) {
  return new Set(
    (text.toLowerCase().match(/[\p{L}\p{N}_-]+/gu) ?? [])
      .filter((x) => !filler.has(x))
      .map((x) => (/^(blocked|blocking|blockers?)$/.test(x) ? "block" : x)),
  );
}
function unit(v: number[]) {
  if (!Array.isArray(v) || !v.every(Number.isFinite))
    throw Error("Invalid embedding");
  const norm = Math.sqrt(v.reduce((sum, n) => sum + n * n, 0));
  if (!Number.isFinite(norm) || !norm) throw Error("Invalid norm");
  return v.map((n) => n / norm);
}

function cosines(batch: number[][]) {
  const [query, ...docs] = batch.map(unit);
  if (!query || docs.some((v) => v.length !== query.length))
    throw Error("Invalid batch");
  return docs.map((v) => v.reduce((sum, n, j) => sum + n * query[j], 0));
}
export async function searchBrief(
  p: Project,
  query: string,
  embed?: Embed,
  maxEmbedRecords = 64,
): Promise<Brief> {
  if (!lead(p)) throw Error("Lead access required");
  const terms = [...tokens(query)];
  const ids = terms.filter((x) => /^pb-\d+$/.test(x));
  const ranked = records(p).flatMap((hit) => {
    const text = [hit.title, hit.label, hit.text].join(" ");
    const words = tokens(text);
    if (ids.length && !ids.some((id) => words.has(id))) return [];
    const exact = hit.kind === "task" && ids.includes(hit.key.toLowerCase());
    const matches = terms.filter((term) => words.has(term)).length;
    return [
      { hit, text, score: exact ? 3 : matches / Math.max(1, terms.length) },
    ];
  });
  let mode: Brief["mode"] = p.policy.paused ? "paused" : "keyword";
  // Never embed only a prefix of the project and imply full semantic coverage.
  if (embed && !p.policy.paused && !ids.length && ranked.length) {
    if (ranked.length > maxEmbedRecords) mode = "limit";
    else
      try {
        const response = await embed([
          "search_query: " + query,
          ...ranked.map((r) => "search_document: " + r.text.slice(0, 1000)),
        ]);
        const local = Array.isArray(response);
        const scores = local ? cosines(response) : response.similarities;
        if (scores.length !== ranked.length || !scores.every(Number.isFinite))
          throw Error("Invalid batch");
        scores.forEach((score, i) => {
          if (score >= 0.65) ranked[i].score += score;
        });
        mode = local ? "hybrid" : "persistent";
      } catch {
        mode = "offline";
      }
  }
  return {
    mode,
    hits: ranked
      .filter((r) => r.score > 0)
      .sort((a, b) => b.score - a.score)
      .slice(0, 6)
      .map(({ hit }) => ({
        ...hit,
        text: hit.text.length > 480 ? hit.text.slice(0, 480) + "…" : hit.text,
      })),
  };
}

// Walk upstream before suggesting work. Completed tasks terminate a branch.
export function planTask(p: Project, task: Task) {
  const tasks = new Map(p.tasks.map((t) => [t.id, t]));
  const pending: Task[] = [];
  const stack = [task],
    seen = new Set([task.id]);
  const missing: string[] = [];
  if (task.status !== "Done")
    for (const t of stack)
      for (const id of t.deps) {
        if (seen.has(id)) continue;
        seen.add(id);
        const dep = tasks.get(id);
        if (!dep) missing.push(id);
        else if (dep.status !== "Done") {
          pending.push(dep);
          stack.push(dep);
        }
      }
  const impact = blockers(p).find((b) => seen.has(b.task.id));
  const focus =
    impact?.task ??
    pending.find((t) =>
      t.deps.every((id) => tasks.get(id)?.status === "Done"),
    ) ??
    task;
  const investigation = investigate(p, focus.id);
  const proposal = p.proposals.find((q) => q.task === focus.id && open(q));
  const checks = p.verification
    ?.find((v) => v.task === focus.id && v.revision === focus.revision)
    ?.checks.filter((c) => !c.passed);
  const action = p.policy.paused
    ? "paused"
    : missing.length
      ? "missing"
      : task.status === "Done"
        ? "done"
        : proposal
          ? "review"
          : (investigation?.action ?? (checks?.length ? "checks" : "inspect"));
  return {
    focus,
    pending,
    missing,
    impact,
    investigation,
    proposal,
    checks,
    action,
  } as const;
}

export type AnswerRequest = {
  expected_version: number;
  query: string;
  previous: string;
  records: Pick<Hit, "key" | "kind" | "label" | "claim">[];
  preview?: string;
  consent?: boolean;
};
export type Preview = {
  preview: string;
  tokens: number;
  excerpt: {
    question: string;
    previous_question: string;
    records: Record<string, string>;
  };
};
export type Answer = {
  run_id: string;
  reason: string;
  status: string;
  answers: { text: string; ref: string; quote: string }[];
};
export type AnswerResult = Preview | Answer;

// Rank by impact before capping the review. Existing questions are never reposted.
export function followUps(p: Project) {
  const ranked = blockers(p);
  const ready = ranked.flatMap(({ task, affected }) => {
    const review = investigate(p, task.id);
    return review?.action === "ask" &&
      !review.answers.length &&
      !review.conflict
      ? [{ task, affected, question: review.question }]
      : [];
  });
  return {
    total: ranked.length,
    eligible: ready.length,
    batch: ready.slice(0, 10),
  };
}
