import { BlockerSweep } from "./blocker-sweep";
import { BriefAnswer } from "./brief-answer";
import { useEffect, useRef, useState } from "react";
import {
  ArrowRight,
  ArrowUpRight,
  BrainCircuit,
  GitBranch,
  Search,
} from "../components/icons";
import { useApp } from "../components/ui";
import { planTask, type Brief, type Hit } from "../services/brief";
import { ref, refSource } from "../services/domain";
import type { Task } from "../services/contracts";

const modes = {
  persistent: "Local semantic + keyword search · PostgreSQL memory",
  hybrid: "Local semantic + keyword search",
  paused: "Keyword search · automation paused",
  offline: "Keyword search · local model unavailable",
  limit: "Keyword search · above semantic batch limit",
  keyword: "Keyword search",
};
const advice = {
  paused: "Automation is paused. Review the task manually.",
  missing: "Check the missing dependencies before planning work.",
  done: "Work is marked complete. Review the recorded outcome.",
  review: "A proposal is open. Review it before making another change.",
  waiting:
    "A follow-up is pending. Check the conversation before asking again.",
  conflict: "Resolve the conflicting evidence before delegating.",
  delegate:
    "Eligible teammates are available. Review capacity and propose an owner.",
  verify: "A reply is available. Verify the fix before clearing the blocker.",
  ask: "Confirm what will clear the blocker and when the fix can be verified.",
  checks: "Review the outstanding checks before moving this work forward.",
  inspect: "Confirm the owner and acceptance criteria with the team.",
};
function NextStep({ task }: { task: Task }) {
  const { p, show, go } = useApp();
  const {
    focus,
    impact,
    pending,
    missing,
    checks,
    action,
    investigation,
    proposal,
  } = planTask(p, task);
  const details = (t: Task) => show({ name: "Task details", t });
  const [label, run] = (
    {
      review: [
        "Review proposal",
        () => show({ name: "Review proposal", q: proposal }),
      ],
      delegate: ["Review owners", () => show({ name: "Delegate", t: focus })],
      waiting: ["Open inbox", () => go("Inbox")],
      conflict: ["Review memory", () => go("Memory & evidence")],
      ask: ["Resolve on Today", () => go("Today")],
      checks: ["Review checks", () => go("Testing & release")],
      verify: ["Review checks", () => go("Testing & release")],
    } as Partial<Record<keyof typeof advice, [string, () => void]>>
  )[action] ?? ["Open task", () => details(focus)];
  return (
    <section className="panel brief-plan">
      <small>
        <GitBranch size={16} /> Next step for {task.id}
      </small>
      <h2>
        {focus.id} · {focus.title}
      </h2>
      <p>{advice[action]}</p>
      <button className="primary" onClick={run}>
        {label}
        <ArrowRight size={15} />
      </button>
      {investigation?.citations.map((c) => (
        <button
          className="brief-proof"
          key={refSource(c.source) + ":" + c.line}
          onClick={() => show({ name: "Review source", s: c.source })}
        >
          <small>
            {c.origin} · {refSource(c.source)} · line {c.line}
          </small>
          “{c.quote}”
        </button>
      ))}
      {pending.length > 0 && (
        <div>
          <strong>Open prerequisites</strong>
          {pending.map((t) => (
            <button
              key={t.id}
              className="brief-link"
              onClick={() => details(t)}
            >
              {t.id} · {t.title}
            </button>
          ))}
        </div>
      )}
      {missing.length > 0 && <p>Missing · {missing.join(", ")}</p>}
      {impact && (
        <div>
          <strong>
            {impact.affected.length} downstream{" "}
            {impact.affected.length === 1 ? "task" : "tasks"}
          </strong>
          {impact.affected.map((t) => (
            <button
              className="brief-link"
              key={t.id}
              onClick={() => details(t)}
            >
              {t.id} · {t.title}
            </button>
          ))}
        </div>
      )}
      {checks && (
        <div>
          <strong>
            {checks.length} unresolved checks on {focus.id}
          </strong>
          {checks.map((c, i) => (
            <p key={i}>{c.label}</p>
          ))}
        </div>
      )}
    </section>
  );
}

export function ProjectBrief() {
  const { p, service, show, refresh } = useApp();
  const [query, setQuery] = useState("");
  const [result, setResult] = useState<Brief>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  const blocked = p.tasks.find((t) => t.status === "Blocked");
  const dependent = p.tasks.find((t) => t.deps.length);
  const prompts = [
    ...new Set(
      [
        blocked && "What’s blocking " + blocked.id + "?",
        dependent && "Dependencies for " + dependent.id,
        ...p.artifacts
          .filter((a) => a.approved && a.kind !== "Claim")
          .map((a) => a.kind),
        ...p.tasks.map((t) => t.title.trim().slice(0, 55)),
      ].filter((q): q is string => Boolean(q)),
    ),
  ].slice(0, 3);
  async function search(value: string) {
    const q = value.trim();
    if (!q || !service.brief) return;
    active.current?.abort();
    const controller = (active.current = new AbortController());
    setQuery(q);
    setBusy(true);
    setResult(undefined);
    setError("");
    try {
      const data = await service.brief(
        p.id,
        p.me,
        p.version,
        q,
        controller.signal,
      );
      if (!controller.signal.aborted) setResult(data);
    } catch (e) {
      if (!controller.signal.aborted)
        setError(e instanceof Error ? e.message : "Could not load the brief.");
    } finally {
      if (!controller.signal.aborted) setBusy(false);
    }
  }
  function open(hit: Hit) {
    if (hit.kind === "task")
      show({ name: "Task details", t: p.tasks.find((t) => t.id === hit.key) });
    if (hit.kind === "source")
      show({
        name: "Review source",
        s: p.sources.find((s) => refSource(s) === hit.key),
      });
    if (hit.kind === "artifact") {
      const a = p.artifacts.find((a) => ref(a) === hit.key);
      if (a) show({ name: a.kind, a });
    }
  }
  const first = result?.hits[0];
  const task =
    first?.kind === "task"
      ? p.tasks.find((t) => t.id === first.key)
      : undefined;
  return (
    <div className="brief">
      <section className="panel brief-search">
        <small>
          <BrainCircuit size={18} /> {p.name} · Revision {p.version}
        </small>
        <h2>What needs attention?</h2>
        <p>
          Find tasks, approved records and current memory. Search runs locally
          and changes nothing.
        </p>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void search(query);
          }}
        >
          <Search size={19} />
          <input
            aria-label="Search project evidence"
            placeholder="Try a task ID, decision or topic"
            value={query}
            maxLength={240}
            onChange={(e) => {
              active.current?.abort();
              setBusy(false);
              setResult(undefined);
              setError("");
              setQuery(e.target.value);
            }}
          />
          <button className="primary" disabled={busy || !query.trim()}>
            {busy ? "Searching…" : "Build brief"}
            <ArrowRight size={16} />
          </button>
        </form>
        <div className="brief-prompts">
          {prompts.map((q) => (
            <button key={q} onClick={() => search(q)}>
              {q}
            </button>
          ))}
        </div>
      </section>
      {!result && !busy && !query && <BlockerSweep />}
      <div role="status">
        {busy ? "Checking project evidence…" : result ? modes[result.mode] : ""}
      </div>
      {error && (
        <p role="alert">
          {error} <button onClick={refresh}>Refresh project</button>
        </p>
      )}
      {result && first && (
        <BriefAnswer hits={result.hits} query={query} open={open} />
      )}
      {result &&
        (!first ? (
          <section className="panel">
            <h2>No matching evidence</h2>
            <p>Try an exact task ID or a term from an approved record.</p>
          </section>
        ) : (
          <div className={task ? "brief-grid" : ""}>
            <section className="panel brief-results">
              <h2>Matching evidence</h2>
              {result.hits.map((hit) => (
                <button
                  className="brief-hit"
                  key={JSON.stringify([
                    hit.kind,
                    hit.claim,
                    hit.key,
                    hit.label,
                    hit.title,
                    hit.text,
                  ])}
                  onClick={() => open(hit)}
                >
                  <small>
                    {hit.label}
                    <ArrowUpRight size={15} />
                  </small>
                  <strong>{hit.title}</strong>
                  <span>{hit.text}</span>
                </button>
              ))}
            </section>
            {task && <NextStep task={task} />}
          </div>
        ))}
    </div>
  );
}
