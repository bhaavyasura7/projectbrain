import { useState } from "react";
import { useApp } from "../components/ui";
import { followUps } from "../services/brief";

export function BlockerSweep() {
  const { p, send, busy, show, go } = useApp();
  const [review, setReview] = useState(false);
  const [omitted, setOmitted] = useState<string[]>([]);
  const [edits, setEdits] = useState<Record<string, string>>({});
  if (p.policy.paused) return null;
  const { total, eligible, batch } = followUps(p);
  if (!total) return null;
  const items = batch
    .filter((r) => !omitted.includes(r.task.id))
    .map(({ task, question }) => ({
      task: task.id,
      revision: task.revision,
      question: (edits[task.id] ?? question).trim(),
    }));
  return (
    <section className="panel brief-conversation">
      <h2>Blocker follow-ups</h2>
      <p>
        {total} blocked · {eligible} ready for a new question.{" "}
        {eligible > 10
          ? "Review the ten highest-impact tasks first."
          : "Review existing conversations, conflicts and delegation options on Today."}
      </p>
      {!review ? (
        eligible ? (
          <button onClick={() => setReview(true)}>Review follow-ups</button>
        ) : (
          <button onClick={() => go("Today")}>Review blockers on Today</button>
        )
      ) : (
        <>
          {batch.map(({ task, affected, question }) => (
            <div className="brief-turn" key={task.id}>
              <label>
                <input
                  type="checkbox"
                  disabled={busy}
                  checked={!omitted.includes(task.id)}
                  onChange={(e) =>
                    setOmitted(
                      e.target.checked
                        ? omitted.filter((id) => id !== task.id)
                        : [...omitted, task.id],
                    )
                  }
                />{" "}
                {task.id} · {task.title}
              </label>
              <button
                className="brief-link"
                onClick={() => show({ name: "Task details", t: task })}
              >
                {affected.length} downstream · Review task
              </button>
              <textarea
                aria-label={"Question for " + task.id}
                disabled={busy || omitted.includes(task.id)}
                value={edits[task.id] ?? question}
                maxLength={320}
                onChange={(e) =>
                  setEdits({ ...edits, [task.id]: e.target.value })
                }
              />
            </div>
          ))}
          <p>
            Approval posts the selected questions to the project inbox and saves
            a draft report. No external messages are sent.
          </p>
          <button
            className="primary"
            disabled={busy || !items.length || items.some((i) => !i.question)}
            onClick={() => send({ type: "triage", items }, "Inbox")}
          >
            Approve {items.length} and save draft
          </button>{" "}
          <button disabled={busy} onClick={() => setReview(false)}>
            Cancel
          </button>
        </>
      )}
    </section>
  );
}
