import { AssignmentPreview } from "./assignment-preview";
import { useState, useId } from "react";
import {
  Panel,
  Row,
  Field,
  Empty,
  useApp,
  person,
  pretty,
} from "../components/ui";
import { lead, open, latest, ref } from "../services/domain";
import { forecast, ics } from "../services/planning";
import type { Task } from "../services/contracts";
export function download(name: string, text: string, type = "text/plain") {
  const url = URL.createObjectURL(new Blob([text], { type })),
    a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}
export function CalendarExport() {
  const { p, service } = useApp();
  const [busy, setBusy] = useState(false);
  return (
    <button
      disabled={busy || !p.tasks.some((t) => t.date)}
      onClick={async () => {
        if (!service?.calendarIcs) {
          download("project-deadlines.ics", ics(p), "text/calendar");
          return;
        }
        setBusy(true);
        try {
          const blob = await service.calendarIcs(p.id);
          download("project-deadlines.ics", await blob.text(), "text/calendar");
        } catch {
          download("project-deadlines.ics", ics(p), "text/calendar");
        } finally {
          setBusy(false);
        }
      }}
    >
      {busy ? "Exporting…" : "Export deadlines (.ics)"}
    </button>
  );
}
export function Allocation() {
  const { p, send, busy } = useApp();
  if (!lead(p)) return null;
  const unassigned = (p.allocationOptions || []).filter((e) =>
    p.tasks.some((t) => t.id === e.id && !t.owner),
  );
  return (
    <Panel title="Plan assignments">
      <p>
        The planner prioritizes high-priority work and scarce skills. It checks
        overlapping deadlines against weekday limits, calendar commitments and
        verified capacity. Existing assignments stay in place. Every assignment
        needs approval and acceptance.
      </p>
      {(p.assignmentRisks || []).map((r) => (
        <p className="warning" key={r.task}>
          {r.task} · {r.reason} · review required
        </p>
      ))}
      {(p.allocationOptions || []).map((entry) => (
        <details key={entry.id}>
          <summary>
            {entry.id} · {p.tasks.find((t) => t.id === entry.id)?.title}
            {p.tasks.find((t) => t.id === entry.id)?.owner
              ? " · manual reassignment only"
              : ""}
          </summary>
          {entry.candidates.map((c) => (
            <Row
              key={c.owner}
              title={person(p, c.owner)}
              sub={c.reason || "Eligible"}
            />
          ))}
          {!entry.candidates.length && <p>No verified profiles available</p>}
        </details>
      ))}
      {p.assignmentPreview ? (
        <AssignmentPreview key={JSON.stringify([p.id, p.me, p.version])} />
      ) : (
        <button
          className="primary"
          disabled={
            busy ||
            p.policy.paused ||
            !unassigned.some((e) => e.candidates.some((c) => !c.reason))
          }
          onClick={() => send({ type: "autoAllocate" }, "Approvals")}
        >
          Generate assignment proposals
        </button>
      )}
    </Panel>
  );
}
export function Graph() {
  const { p, show } = useApp(),
    id = useId().replace(/[^a-zA-Z0-9]/g, ""),
    [focus, choose] = useState("");
  const data = forecast(p);
  const rows = data.filter(
    ({ task: t }) =>
      !focus ||
      t.id === focus ||
      t.deps.includes(focus) ||
      p.tasks.find((x) => x.id === focus)?.deps.includes(t.id),
  );
  const index = new Map(rows.map(({ task }, i) => [task.id, i]));
  return (
    <Panel title="Dependency graph">
      <Field
        label="Focus on a task and its direct links"
        value={focus}
        set={choose}
        options={[
          ["", "All verified paths"],
          ...data.map(
            (x) =>
              [x.task.id, x.task.id + " " + x.task.title] as [string, string],
          ),
        ]}
      />
      <p>
        Earliest dates use eight-hour weekdays. Select a task to review its
        dependencies. Dotted labels show proposed dates.
      </p>
      <div className="scroll graph">
        <div style={{ minWidth: 600, position: "relative" }}>
          <svg
            width="106"
            height={rows.length * 70}
            style={{ position: "absolute", pointerEvents: "none" }}
            aria-hidden
          >
            <defs>
              <marker
                id={id}
                markerWidth="6"
                markerHeight="6"
                refX="5"
                refY="3"
                orient="auto"
              >
                <path d="M0 0L6 3L0 6Z" fill="currentColor" />
              </marker>
            </defs>
            {rows.flatMap(({ task: t }, i) =>
              t.deps
                .filter((d) => index.has(d))
                .map((d) => {
                  const j = index.get(d)!,
                    x = 75 - (j % 6) * 11;
                  return (
                    <path
                      key={d + t.id}
                      d={[
                        "M",
                        102,
                        j * 70 + 35,
                        "H",
                        x + 8,
                        "q-8 0 -8 8",
                        "V",
                        i * 70 + 27,
                        "q0 8 8 8H100",
                      ].join(" ")}
                      stroke="currentColor"
                      fill="none"
                      markerEnd={"url(#" + id + ")"}
                    />
                  );
                }),
            )}
          </svg>
          {rows.map(({ task: t, start, end, late }) => (
            <button
              key={t.id}
              className="graph-node"
              onClick={() => show({ name: "Task details", t })}
            >
              <span className="grow">
                <strong>
                  {t.id} · {t.title}
                </strong>
                <small>
                  {t.deps.join(" + ") || "No predecessor"} · {pretty(start)} →{" "}
                  {pretty(end)}
                </small>
              </span>
              {p.proposals
                .filter((q) => q.task === t.id && open(q) && q.patch.date)
                .map((q) => (
                  <span key={q.id} className="proposed">
                    {pretty(q.patch.date!)}
                  </span>
                ))}
              <span className={late ? "danger" : ""}>
                {late ? "Past target" : t.status}
              </span>
            </button>
          ))}
        </div>
      </div>
      {!rows.length && <Empty />}
    </Panel>
  );
}
export function Alternate({ task: t, option }: { task: Task; option: string }) {
  const { send, p } = useApp(),
    [deps, set] = useState(t.deps),
    [question, ask] = useState("");
  if (option === "Ask lead")
    return (
      <>
        <Field
          label="Question for the lead"
          value={question}
          type="area"
          set={ask}
        />
        <button
          className="primary"
          disabled={!question.trim()}
          onClick={() =>
            send({ type: "questions", task: t.id, question }, "Inbox")
          }
        >
          Add to project inbox
        </button>
      </>
    );
  return (
    <>
      {option === "Resequence" && (
        <>
          <p>Current predecessors · {t.deps.join(", ") || "None"}</p>
          {p.tasks
            .filter((x) => x.id !== t.id)
            .map((x) => (
              <label key={x.id}>
                <input
                  type="checkbox"
                  checked={deps.includes(x.id)}
                  onChange={(e) =>
                    set(
                      e.target.checked
                        ? [...deps, x.id]
                        : deps.filter((d) => d !== x.id),
                    )
                  }
                />
                {x.id} · {x.title}
              </label>
            ))}
        </>
      )}
      <button
        className="primary"
        disabled={option === "Resequence" && deps.join() === t.deps.join()}
        onClick={() =>
          send(
            {
              type: "replans",
              id: t.id,
              option,
              date: t.date,
              ...(option === "Resequence" ? { deps } : {}),
            },
            option === "Resequence" ? "Approvals" : "Audit & runs",
          )
        }
      >
        {option === "Resequence"
          ? "Propose new sequence"
          : "Record decision to keep date"}
      </button>
    </>
  );
}
export function Questions() {
  const { p, send } = useApp();
  return (
    <>
      {p.notes?.map((n, i) => (
        <section key={i} className="subcard">
          <strong>
            {n.task} · {n.automatic ? "Deadline watch" : person(p, n.author)}
          </strong>
          <p>{n.question}</p>
          {n.answer ? (
            <blockquote>{n.answer}</blockquote>
          ) : (
            lead(p) && (
              <form
                onSubmit={(e) => {
                  e.preventDefault();
                  send({
                    type: "questions",
                    ...(n.id
                      ? { id: n.id, task: n.task, question: n.question }
                      : n),
                    answer: String(new FormData(e.currentTarget).get("answer")),
                  });
                }}
              >
                <label>
                  Lead response
                  <textarea name="answer" required />
                </label>
                <button>Respond</button>
              </form>
            )
          )}
        </section>
      ))}
    </>
  );
}
export function ScopeMap() {
  const { p, show } = useApp(),
    approved = latest(p.artifacts, true);
  return (
    <Panel title="Traceability">
      <p>
        Follow approved versions to their linked work. A superseded target needs
        verification again.
      </p>
      {latest(p.artifacts).map((a) => (
        <details key={a.id}>
          <summary>
            {ref(a)} · {a.title}
          </summary>
          {a.links.map((k) => {
            const target = p.artifacts.find((b) => ref(b) === k),
              task = p.tasks.find((t) => t.id + "@" + t.revision === k),
              valid = task || approved.some((b) => ref(b) === k);
            return (
              <Row
                key={k}
                title={
                  k +
                  " · " +
                  (target?.title || task?.title || "Historical task")
                }
                sub={!valid ? "Stale" : a.approved ? "Verified" : "Proposed"}
                on={
                  target
                    ? () => show({ name: target.kind, a: target })
                    : task
                      ? () => show({ name: "Task details", t: task })
                      : undefined
                }
              />
            );
          })}
          {approved
            .filter((b) => b.links.includes(ref(a)))
            .map((b) => (
              <Row
                key={b.id}
                title={b.title}
                sub={b.kind + " · " + ref(b)}
                on={() => show({ name: b.kind, a: b })}
              />
            ))}
          {p.tasks
            .filter((t) => t.requirement === a.id)
            .map((t) => (
              <Row
                key={t.id}
                title={t.title}
                sub={t.id + " · " + t.status}
                on={() => show({ name: "Task details", t })}
              />
            ))}
        </details>
      ))}
    </Panel>
  );
}
