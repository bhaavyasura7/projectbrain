import { StandupAssignment } from "./standup-assignment";
import { useState } from "react";
import { useApp, person } from "../components/ui";
import { ArrowRight, GitBranch } from "../components/icons";
import { refSource } from "../services/domain";
import { contextFor, type PlanItem } from "../services/standup-plan";

export function StandupPlan({ items }: { items: PlanItem[] }) {
  const { p, review, focusCandidate } = useApp();
  const [selected, select] = useState(focusCandidate ?? "");

  const active =
    items.find((i) => i.candidate.id === selected) ??
    items.find(
      (i) =>
        refSource(i.source) === review?.source &&
        i.candidate.line === review?.focusLine,
    ) ??
    items.find((i) => refSource(i.source) === review?.source) ??
    items[0];
  if (!active) return null;
  return (
    <section className="panel standup-plan" aria-label="Standup action plan">
      <div className="between">
        <h2>Standup action plan</h2>
        <small>
          {items.length} linked {items.length === 1 ? "update" : "updates"}
        </small>
      </div>
      {items.length > 1 && (
        <select
          aria-label="Choose a standup update"
          value={active.candidate.id}
          onChange={(e) => select(e.target.value)}
        >
          {items.map(({ task, candidate, source }) => (
            <option key={candidate.id} value={candidate.id}>
              {task.id} · {candidate.kind} · {source.date} · line{" "}
              {candidate.line}
            </option>
          ))}
        </select>
      )}
      <Action key={active.candidate.id + ":" + p.version} item={active} />
    </section>
  );
}

function Action({ item }: { item: PlanItem }) {
  const { p, show, go, review, send, busy } = useApp();
  const { task, source, candidate, proposal } = item;
  const { step, memory, eligible, affected, checks, investigation } =
    contextFor(p, item, review);
  const [question, edit] = useState(investigation?.question ?? "");
  function focusReview() {
    const details = document.getElementById("candidate-" + candidate.id);
    if (details instanceof HTMLDetailsElement) {
      details.open = true;
      details.querySelector("summary")?.focus();
      details.scrollIntoView({ block: "start" });
    }
  }
  const actions = {
    review: ["Review the statement", focusReview],
    resolve: ["Review commitment", focusReview],
    proposal: [
      "Review proposal",
      () => show({ name: "Review proposal", q: proposal }),
    ],
    inspect: ["Inspect task", () => show({ name: "Task details", t: task })],
    verify: ["Review checks", () => go("Testing & release")],
    conflict: ["Resolve conflicting memory", () => go("Memory & evidence")],
    wait: ["View pending question", () => go("Inbox")],
    delegate: [
      "Review eligible owners",
      () => show({ name: "Delegate", t: task }),
    ],
    paused: ["Automation paused", () => {}],
    ask: [
      "Post question to inbox",
      () =>
        send(
          { type: "questions", task: task.id, question: question.trim() },
          "Inbox",
        ),
    ],
  } as const;
  const [label, run] = actions[step];
  const canReplan =
    step !== "paused" &&
    step !== "conflict" &&
    !proposal &&
    !["review", "resolve", "wait"].includes(step) &&
    !task.owner;
  return (
    <>
      <div className="standup-columns">
        <div>
          <small>
            {refSource(source)} · line {candidate.line} ·{" "}
            {candidate.speaker || "Unknown speaker"}
          </small>
          <blockquote>{candidate.quote}</blockquote>
          <button
            className="text"
            onClick={() => show({ name: "Review source", s: source })}
          >
            Review source
          </button>
          {memory.length > 0 && (
            <details>
              <summary>
                {memory.length} related memory{" "}
                {memory.length === 1 ? "record" : "records"}
              </summary>
              {memory.map((c) => (
                <button
                  key={c.id}
                  className="standup-proof"
                  onClick={() =>
                    show({
                      name: "Review source",
                      s: p.sources.find((s) => refSource(s) === c.source),
                    })
                  }
                >
                  <small>
                    {c.status} · {c.source} · line {c.line}
                  </small>
                  {c.subject} · {c.value}
                </button>
              ))}
            </details>
          )}
        </div>
        <div>
          <small>
            {item.applied ? "Approved status change" : candidate.status} ·{" "}
            {task.status}
          </small>
          <h3>
            {task.id} · {task.title}
          </h3>
          <p>
            {task.owner ? person(p, task.owner) : "Unassigned"} ·{" "}
            {task.date ? "Due " + task.date : "No due date"}
          </p>
          {!task.owner && (
            <p>
              {eligible.length} eligible{" "}
              {eligible.length === 1 ? "owner" : "owners"} verified by capacity
              checks
            </p>
          )}
          {checks && (
            <details>
              <summary>{checks.length} outstanding checks</summary>
              {checks.map((c, i) => (
                <p key={i}>{c.label}</p>
              ))}
            </details>
          )}
          {affected.length > 0 && (
            <details>
              <summary>
                <GitBranch size={15} /> {affected.length} downstream ·{" "}
                {affected[0].date
                  ? "earliest deadline " + affected[0].date
                  : "unscheduled"}
              </summary>
              {affected.map((t) => (
                <button
                  className="standup-proof"
                  key={t.id}
                  onClick={() => show({ name: "Task details", t })}
                >
                  {t.id} · {t.title} · {t.date || "Unscheduled"}
                </button>
              ))}
            </details>
          )}
        </div>
      </div>
      {(step === "review" || step === "resolve") &&
        candidate.kind === "commitment" &&
        !task.owner &&
        !proposal && <StandupAssignment item={item} />}
      {step === "wait" && investigation?.waiting && (
        <p className="standup-wait">
          <strong>Waiting for a lead</strong>
          {investigation.waiting.question}
        </p>
      )}
      {step === "verify" &&
        investigation?.answers.map((a, i) => (
          <p key={a.id ?? i} className="standup-wait">
            <strong>Lead response · verify before changing status</strong>
            {a.answer}
          </p>
        ))}
      {step === "ask" && (
        <label>
          {investigation?.aiDraft
            ? "Sarvam draft · review before posting"
            : "Question for the lead"}
          <textarea
            value={question}
            maxLength={320}
            onChange={(e) => edit(e.target.value)}
          />
        </label>
      )}
      <div className="row">
        <button
          className="primary"
          disabled={
            busy || step === "paused" || (step === "ask" && !question.trim())
          }
          onClick={run}
        >
          {label}
          <ArrowRight size={15} />
        </button>
        {canReplan && (affected.length > 0 || task.date) && (
          <button onClick={() => show({ name: "Replan", t: task })}>
            Review schedule
          </button>
        )}
      </div>
    </>
  );
}
