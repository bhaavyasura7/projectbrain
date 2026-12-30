import { useState } from "react";
import { Field, Panel, Row, useApp } from "../components/ui";
import { draftContext, workDrafts } from "../services/work-drafts";

export function WorkDrafts({ source }: { source: string }) {
  const { p, focusCandidate } = useApp();
  const items = workDrafts(p, source);
  const [selected, select] = useState(focusCandidate);
  const active = items.find((x) => x.candidate.id === selected) ?? items[0];
  if (!active) return null;
  return (
    <Panel
      title="New work from standups"
      action={<small>{items.length} to review</small>}
    >
      {items.length > 1 && (
        <Field
          label="Statement"
          value={active.candidate.id}
          set={select}
          options={items.map((x) => [
            x.candidate.id,
            x.title + " · " + x.source + " · line " + x.candidate.line,
          ])}
        />
      )}
      <Draft key={active.candidate.reviewHash} item={active} />
    </Panel>
  );
}

function Draft({ item }: { item: ReturnType<typeof workDrafts>[number] }) {
  const { p, send, busy, show } = useApp();
  const { candidate: c, source } = item;
  const [title, rename] = useState(item.title);
  const [date, due] = useState(c.due ?? "");
  const [start, begin] = useState("");
  const [hours, estimate] = useState("");
  const { duplicate, related, claims, dates } = draftContext(p, title, c);
  const invalid =
    !title.trim() ||
    title.length > 240 ||
    !!duplicate ||
    !!(start && date && start > date) ||
    (!!hours && !(Number(hours) > 0 && Number(hours) <= 100000));
  return (
    <div className="standup-columns">
      <div>
        <small>
          {source} · line {c.line} · {c.speaker || "Speaker unknown"}
        </small>
        <blockquote>{c.quote}</blockquote>
        <h3>Project context</h3>
        {duplicate && (
          <p className="warning">An existing task has the same title.</p>
        )}
        {[...(duplicate ? [duplicate] : []), ...related.map((x) => x.task)].map(
          (task) => (
            <Row
              key={task.id}
              title={task.id + " · " + task.title}
              sub={[task.status, task.date].filter(Boolean).join(" · ")}
              on={() => show({ name: "Task details", t: task })}
            />
          ),
        )}
        {dates.length > 0 && (
          <p>
            Check dependencies before confirming the date. Related work is
            scheduled later.
          </p>
        )}
        {claims.map((m) => (
          <details key={m.id}>
            <summary>
              {m.status} · {m.subject}
            </summary>
            <p>{m.value}</p>
            <blockquote>{m.quote}</blockquote>
            <small>
              {m.source} · line {m.line}
            </small>
          </details>
        ))}
        {!claims.length && !related.length && !duplicate && (
          <p>No matching task or reviewed decision found.</p>
        )}
      </div>
      <div>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            if (busy || invalid || p.policy.paused || !c.reviewHash) return;
            void send(
              {
                type: "candidateReview",
                id: c.id,
                hash: c.reviewHash,
                revision: c.reviewRevision ?? 0,
                action: "draft",
                note: "Approved a new task from the cited statement.",
                draft: {
                  title: title.trim(),
                  start,
                  date,
                  hours: hours ? Number(hours) : null,
                },
              },
              "Approvals",
            );
          }}
        >
          <Field label="Proposed task" value={title} set={rename} required />
          <div className="pair">
            <Field label="Start" type="date" value={start} set={begin} />
            <Field label="Due" type="date" value={date} set={due} />
          </div>
          <label>
            Estimated hours
            <input
              type="number"
              min="0.01"
              step="any"
              max="100000"
              value={hours}
              onChange={(e) => estimate(e.target.value)}
            />
          </label>
          {start && date && start > date && (
            <p role="alert">The due date precedes the start.</p>
          )}
          <p>
            {p.policy.paused
              ? "Automation is paused."
              : "Creates an unassigned draft. Confirm ownership separately."}
          </p>
          <button
            className="primary"
            disabled={busy || invalid || p.policy.paused}
          >
            Approve and create draft
          </button>
        </form>
      </div>
    </div>
  );
}
