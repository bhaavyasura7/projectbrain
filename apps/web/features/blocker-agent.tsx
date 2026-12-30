import { useMemo, useState } from "react";
import { useApp } from "../components/ui";
import { BrainCircuit, ChevronRight } from "../components/icons";
import { blockers, investigate } from "../services/blockers";
import { refSource } from "../services/domain";

export function BlockerAgent() {
  const { p, review, refresh, busy, show, go, send, watchingBlockers } =
    useApp();
  const ranked = useMemo(() => blockers(p), [p]);
  const [selected, pick] = useState("");
  const [receipt, record] = useState<{ id: string; text: string }>();
  const [draft, edit] = useState<{ id: string; text: string }>();
  const [expanded, expand] = useState(false);
  const focus = ranked.find((x) => x.task.id === selected) ?? ranked[0];
  const plan = useMemo(
    () => (focus ? investigate(p, focus.task.id, review) : null),
    [p, focus, review],
  );
  if (!focus || !plan) return null;
  const { task, citations, action, waiting, answers, candidates, proposal } =
    plan;
  const draftKey = JSON.stringify([task.id, task.revision, plan.question]);
  const question = draft?.id === draftKey ? draft.text : plan.question;
  const saved =
    receipt?.id === task.id &&
    p.notes?.some(
      (n) =>
        n.task === task.id && n.question === receipt.text && n.author === p.me,
    );
  const owner = p.members.find((m) => m.id === task.owner)?.name;
  const check = p.verification?.find(
    (v) => v.task === task.id && v.revision === task.revision,
  );
  const gaps = check?.checks.filter((c) => !c.passed) ?? [];
  return (
    <section className="panel blocker-agent" aria-label="Blocker agent">
      <div className="between">
        <div className="row">
          <span className="agent-symbol">
            <BrainCircuit size={20} />
          </span>
          <div>
            <strong>Blocker agent</strong>
            <small>
              {ranked.length} blocked · {focus.affected.length} downstream ·
              Revision {p.version}
              {watchingBlockers && " · Watching"}
            </small>
          </div>
        </div>
        <button aria-expanded={expanded} onClick={() => expand(!expanded)}>
          {expanded ? "Collapse" : "Resolve blockers"}{" "}
          <ChevronRight size={15} />
        </button>
      </div>
      {expanded && (
        <>
          <div className="agent-focus">
            <div>
              <h3>
                {task.id} · {task.title}
              </h3>
              <p>
                {owner || "Unassigned"} ·{" "}
                {focus.deadline
                  ? "Earliest linked deadline " + focus.deadline
                  : "No linked deadline"}
              </p>
            </div>
            {ranked.length > 1 && (
              <select
                aria-label="Choose a blocker"
                value={task.id}
                onChange={(e) => {
                  pick(e.target.value);
                  edit(undefined);
                }}
              >
                {ranked.map(({ task }) => (
                  <option key={task.id}>{task.id}</option>
                ))}
              </select>
            )}
          </div>
          <div className="agent-grid">
            <div>
              <small>01 / Trace impact</small>
              <p>
                {focus.affected.length
                  ? "Open work that depends on " + task.id
                  : "No open tasks depend on " + task.id + "."}
              </p>
              <div className="row">
                {focus.affected.slice(0, 6).map((t) => (
                  <button
                    key={t.id}
                    title={t.title}
                    onClick={() => show({ name: "Task details", t })}
                  >
                    {t.id}
                  </button>
                ))}
              </div>
              {focus.affected.length > 6 && (
                <button className="text" onClick={() => go("Timeline")}>
                  See all on timeline
                </button>
              )}
              <p>
                {check?.checks.length
                  ? gaps.length + " unresolved verification checks."
                  : "No verification checks for this revision."}
              </p>
            </div>
            <div>
              <small>02 / Check evidence</small>
              {citations.slice(0, 3).map((c) => (
                <div key={refSource(c.source) + ":" + c.line}>
                  <blockquote>{c.quote}</blockquote>
                  <button
                    className="text"
                    onClick={() => show({ name: "Review source", s: c.source })}
                  >
                    {c.origin} · {refSource(c.source)} · line {c.line}
                  </button>
                </div>
              ))}
              {!citations.length && (
                <p>
                  The board shows a blocker. No current matching source was
                  found.
                </p>
              )}
              {plan.conflict && (
                <p className="warning">
                  Project memory contains conflicting claims.
                </p>
              )}
              <button className="text" onClick={() => go("Standups")}>
                Review standups
              </button>
            </div>
            <div>
              <small>03 / Next action</small>
              {saved && (
                <p role="status">Follow-up verified in the project inbox.</p>
              )}
              {action === "paused" && (
                <p>
                  Automation is paused. The evidence remains available for
                  review.
                </p>
              )}
              {action === "review" && proposal && (
                <>
                  <p>
                    {proposal.status} · {proposal.title}
                  </p>
                  <button
                    onClick={() =>
                      show({ name: "Review proposal", q: proposal })
                    }
                  >
                    Review proposal
                  </button>
                </>
              )}
              {action === "waiting" && waiting && (
                <>
                  <p>Waiting for the lead. An open question already exists.</p>
                  <blockquote>{waiting.question}</blockquote>
                  <button onClick={() => go("Inbox")}>Open inbox</button>
                </>
              )}
              {action === "conflict" && (
                <>
                  <p>
                    Resolve conflicting evidence before recommending a change.
                  </p>
                  <button onClick={() => go("Memory & evidence")}>
                    Review memory
                  </button>
                </>
              )}
              {action === "delegate" && (
                <>
                  <p>
                    {candidates.length} eligible for this task based on verified
                    skills, availability and workload.
                  </p>
                  <button onClick={() => show({ name: "Delegate", t: task })}>
                    Review assignment options
                  </button>
                </>
              )}
              {action === "verify" && (
                <>
                  <p>
                    A lead has replied. Check the evidence before changing the
                    blocked status.
                  </p>
                  {answers.slice(-2).map((n) => (
                    <blockquote key={n.id}>{n.answer}</blockquote>
                  ))}
                  <button onClick={() => go("Testing & release")}>
                    Verify work
                  </button>
                </>
              )}
              {action === "ask" && (
                <>
                  <p>
                    {task.owner
                      ? "Confirm the recovery plan with the lead."
                      : "No verified assignment is available. Ask the lead for a recovery plan."}
                  </p>
                  <label>
                    {plan.aiDraft
                      ? "Sarvam draft · check before posting"
                      : "Draft for the project inbox"}
                    <textarea
                      rows={4}
                      maxLength={2000}
                      value={question}
                      onChange={(e) =>
                        edit({ id: draftKey, text: e.target.value })
                      }
                    />
                  </label>
                  <button
                    className="primary"
                    disabled={busy || !question.trim()}
                    onClick={async () => {
                      const text = question.trim();
                      if (
                        await send({
                          type: "questions",
                          task: task.id,
                          question: text,
                        })
                      ) {
                        record({ id: task.id, text });
                        edit(undefined);
                      }
                    }}
                  >
                    Post to project inbox
                  </button>
                </>
              )}
            </div>
          </div>
          <div className="between">
            <small>
              Ranked by high-priority work, downstream tasks, then deadline.
              Local checks use no credits.
            </small>
            <div className="row">
              <button
                className="text"
                onClick={() => show({ name: "Task details", t: task })}
              >
                Open {task.id}
              </button>
              <button disabled={busy} onClick={refresh}>
                Recheck project
              </button>
            </div>
          </div>
        </>
      )}
    </section>
  );
}
