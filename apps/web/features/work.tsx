import { Graph, CalendarExport, Alternate } from "./planning";
import { DueRecords } from "./verification";
import { useState } from "react";
import { Plus, ChevronLeft, ChevronRight } from "../components/icons";
import { stages, type Task } from "../services/contracts";
import {
  lead,
  day,
  blank,
  gates,
  shift,
  latest,
  remaining,
} from "../services/domain";
import {
  useApp,
  Panel,
  Row,
  Field,
  Tabs,
  Stepper,
  type StepItem,
  person,
  pretty,
} from "../components/ui";
export function Work({ page }: { page: string }) {
  const { p, show, go, send } = useApp(),
    [filter, search] = useState(""),
    [owner, set] = useState("All"),
    today = day(p.zone),
    [date, change] = useState(today);
  const tasks = p.tasks.filter(
    (t) =>
      (owner === "All" || owner === t.owner) &&
      (t.id + t.title + t.labels).toLowerCase().includes(filter.toLowerCase()),
  );
  const open = (t: Task) => show({ name: "Task details", t });
  const month = date.slice(0, 7) + "-01",
    first = shift(month, -((new Date(month).getUTCDay() + 6) % 7));
  const start =
      tasks
        .map((t) => t.start)
        .filter(Boolean)
        .sort()[0] || today,
    end =
      tasks
        .map((t) => t.date)
        .sort()
        .at(-1) || today;
  const pos = (s: string) =>
    (100 * (Date.parse(s) - Date.parse(start))) /
    Math.max(86400000, Date.parse(end) - Date.parse(start) + 86400000);
  return (
    <>
      <div className="between">
        <Tabs
          options={["Board", "Calendar", "Timeline"]}
          value={page}
          set={go}
        />
        {lead(p) && (
          <button className="primary" onClick={() => open(blank(p))}>
            <Plus size={16} /> New task
          </button>
        )}
      </div>
      <div className="row filters">
        <Field label="Find tasks" value={filter} set={search} />
        <Field
          label="Assignee"
          options={[
            "All",
            ["", "Unassigned"],
            ...p.members.map((m) => [m.id, m.name] as [string, string]),
          ]}
          value={owner}
          set={set}
        />
      </div>
      {page === "Calendar" && (
        <>
          <CalendarExport />
          <DueRecords />
        </>
      )}
      {page === "Timeline" && <Graph />}
      {page === "Board" ? (
        <div className="board">
          {stages.map((s) => (
            <section
              key={s}
              onDragOver={(e) => e.preventDefault()}
              onDrop={(e) => {
                const t = tasks.find(
                  (t) => t.id === e.dataTransfer.getData("text/plain"),
                );
                if (
                  t &&
                  lead(p) &&
                  t.status !== s &&
                  confirm("Approve move to " + s + "?")
                )
                  send({ type: "tasks", task: { ...t, status: s } });
              }}
            >
              <h3>
                {s} · {tasks.filter((t) => t.status === s).length}
              </h3>
              {tasks
                .filter((t) => t.status === s)
                .map((t) => (
                  <button
                    key={t.id}
                    draggable={lead(p)}
                    onDragStart={(e) =>
                      e.dataTransfer.setData("text/plain", t.id)
                    }
                    onClick={() => open(t)}
                  >
                    <small>
                      {t.id} · {t.priority} · {t.labels}
                    </small>
                    <strong>{t.title}</strong>
                    <small>
                      {person(p, t.owner)} · {pretty(t.date)}
                    </small>
                  </button>
                ))}
            </section>
          ))}
        </div>
      ) : page === "Calendar" ? (
        <Panel
          title={new Date(month + "T12:00").toLocaleString("en", {
            month: "long",
            year: "numeric",
          })}
          action={
            <div className="row">
              <button
                aria-label="Previous month"
                onClick={() => change(shift(month, -1))}
              >
                <ChevronLeft size={16} />
              </button>
              <button onClick={() => change(today)}>Today</button>
              <button
                aria-label="Next month"
                onClick={() => change(shift(month, 32))}
              >
                <ChevronRight size={16} />
              </button>
            </div>
          }
        >
          <div className="scroll">
            <div className="calendar">
              {"Mon Tue Wed Thu Fri Sat Sun".split(" ").map((x) => (
                <b key={x}>{x}</b>
              ))}
              {Array.from({ length: 42 }, (_, i) => shift(first, i)).map(
                (d) => (
                  <div className={d === today ? "selected" : ""} key={d}>
                    {pretty(d)}
                    {d === today &&
                      p.agenda.map((x) => (
                        <small key={x.time}>
                          {x.time} {x.title}
                        </small>
                      ))}
                    {tasks
                      .filter((t) => t.date === d)
                      .map((t) => (
                        <button key={t.id} onClick={() => open(t)}>
                          {t.title}
                        </button>
                      ))}
                  </div>
                ),
              )}
            </div>
          </div>
          {tasks
            .filter((t) => !t.date)
            .map((t) => (
              <Row
                key={t.id}
                title={t.title}
                sub="Unscheduled"
                on={() => open(t)}
              />
            ))}
        </Panel>
      ) : (
        <Panel title={pretty(start) + " — " + pretty(end)}>
          <p>Verified predecessors → task · bars show approved dates</p>
          {tasks.map((t) => (
            <button className="gantt" key={t.id} onClick={() => open(t)}>
              <span>
                {t.deps.length ? t.deps.join(", ") + " → " : ""}
                {t.id} {t.title}
                <small>
                  {t.hours ? t.hours + " h" : "Unknown estimate"} ·{" "}
                  {pretty(t.date)}
                </small>
              </span>
              <span className="track">
                {t.start && t.date && (
                  <i
                    style={{
                      left: pos(t.start) + "%",
                      width: pos(shift(t.date, 1)) - pos(t.start) + "%",
                    }}
                  />
                )}
              </span>
              {p.proposals
                .filter(
                  (q) =>
                    q.task === t.id && q.patch.date && q.status === "Pending",
                )
                .map((q) => (
                  <small key={q.id}>Proposed → {pretty(q.patch.date!)}</small>
                ))}
            </button>
          ))}
        </Panel>
      )}
    </>
  );
}
export function TaskForm({ task }: { task: Task }) {
  const { p, show, send } = useApp(),
    [t, set] = useState(task),
    [step, setStep] = useState(0),
    admin = lead(p),
    edit = admin || task.owner === p.me;
  const field = (
    key: keyof Task,
    label: string,
    type = "text",
    options?: (string | [string, string])[],
  ) => (
    <Field
      label={label}
      type={type}
      options={options}
      value={String(t[key] ?? "")}
      required={key === "title"}
      set={(v) =>
        set({ ...t, [key]: key === "hours" ? (v ? Number(v) : null) : v })
      }
    />
  );
  const steps: StepItem[] = [
    {
      label: "Basics",
      caption: "Title & scope",
      valid: !!t.title.trim(),
      error: "Enter a task title before continuing.",
      content: (
        <fieldset disabled={!admin} className="step-card">
          {field("title", "Task title")}
          {field("criteria", "Acceptance criteria", "area")}
          {field("requirement", "Approved requirement", "text", [
            "",
            ...latest(p.artifacts, true)
              .filter((a) => a.kind === "Requirement")
              .map((a) => [a.id, a.title] as [string, string]),
          ])}
          {t.requirement === task.requirement && !!task.requirementRevision && (
            <p className="muted">
              Linked to {task.requirement}@{task.requirementRevision}. Later
              scope revisions do not change this link automatically.
            </p>
          )}
        </fieldset>
      ),
    },
    {
      label: "Schedule & skills",
      caption: "Effort & dates",
      content: (
        <fieldset disabled={!admin} className="step-card">
          <div className="pair">
            {field("priority", "Priority", "text", ["High", "Medium", "Low"])}
            {field("hours", "Estimate in hours · blank if unknown", "number")}
            {field("labels", "Labels")}
            {field("skills", "Skills · comma separated")}
            {field("start", "Start", "date")}
            {field("date", "Due date", "date")}
          </div>
        </fieldset>
      ),
    },
    {
      label: "Links & status",
      caption: t.deps.length + " dependencies",
      content: (
        <>
          <fieldset disabled={!admin} className="step-card">
            <h3>Dependencies ({t.deps.length})</h3>
            <div className="check-list">
              {p.tasks
                .filter((x) => x.id !== t.id)
                .map((x) => (
                  <label className="check-item" key={x.id}>
                    <input
                      type="checkbox"
                      checked={t.deps.includes(x.id)}
                      onChange={(e) =>
                        set({
                          ...t,
                          deps: e.target.checked
                            ? [...t.deps, x.id]
                            : t.deps.filter((d) => d !== x.id),
                        })
                      }
                    />
                    <span>
                      <strong>{x.id}</strong> · {x.title}
                    </span>
                  </label>
                ))}
              {!p.tasks.some((x) => x.id !== t.id) && (
                <p>No other tasks in this project yet.</p>
              )}
            </div>
          </fieldset>
          <fieldset disabled={!edit} className="step-card">
            {field("status", "Status", "text", [...stages])}
          </fieldset>
          <div className="step-summary">
            <div>
              <small>Title</small>
              <strong>{t.title || "Untitled"}</strong>
            </div>
            <div>
              <small>Estimate</small>
              <strong>{t.hours ? t.hours + " h" : "Unknown"}</strong>
            </div>
            <div>
              <small>Due date</small>
              <strong>{pretty(t.date)}</strong>
            </div>
            <div>
              <small>Status</small>
              <strong>{t.status}</strong>
            </div>
          </div>
        </>
      ),
    },
    ...(t.revision
      ? [
          {
            label: "Gates & history",
            caption: "Evidence & log",
            content: (
              <>
                <div className="step-card">
                  <h3>Evidence gates</h3>
                  <div className="gate-grid">
                    {Object.entries(gates(p, task)).map(([k, v]) => (
                      <div className="gate-pill" key={k}>
                        <span>{k}</span>
                        <span className={"badge " + (v ? "c3" : "c2")}>
                          {v ? "Passed" : "Unresolved"}
                        </span>
                      </div>
                    ))}
                  </div>
                </div>
                <div className="step-card">
                  <h3>Revision history</h3>
                  {p.history.some((x) => x.id === t.id) ? (
                    p.history
                      .filter((x) => x.id === t.id)
                      .map((x) => (
                        <details key={x.revision}>
                          <summary>Revision r{x.revision}</summary>
                          <pre>{JSON.stringify(x, null, 2)}</pre>
                        </details>
                      ))
                  ) : (
                    <p>No earlier revisions recorded.</p>
                  )}
                </div>
                {admin && (
                  <div className="step-card">
                    <div className="between">
                      <div>
                        <strong>Delete task</strong>
                        <small>Removes this task from the project.</small>
                      </div>
                      <button
                        type="button"
                        className="danger"
                        onClick={() =>
                          confirm("Delete this task?") &&
                          send({ type: "tasks", task, remove: true })
                        }
                      >
                        Delete task
                      </button>
                    </div>
                  </div>
                )}
              </>
            ),
          } satisfies StepItem,
        ]
      : []),
  ];
  return (
    <>
      <div className="dialog-meta">
        <div className="row">
          <span className="badge c0">{t.id}</span>
          <span className="badge c1">r{t.revision}</span>
          <span>Owner: {person(p, t.owner)}</span>
        </div>
        {admin && !!t.revision && (
          <div className="row">
            <button
              type="button"
              onClick={() => show({ name: "Delegate", t: task })}
            >
              {task.owner ? "Reassign" : "Delegate"}
            </button>
            <button
              type="button"
              onClick={() => show({ name: "Replan", t: task })}
            >
              Replan
            </button>
          </div>
        )}
      </div>
      <Stepper
        steps={steps}
        step={step}
        setStep={setStep}
        onSubmit={edit ? () => send({ type: "tasks", task: t }) : undefined}
        submitLabel={admin ? "Approve & save" : "Propose progress"}
        canSubmitAny={!!t.revision && edit}
      />
    </>
  );
}
export function Delegate({ task: t }: { task: Task }) {
  const { p, send } = useApp();
  return (
    <>
      <h3>{t.title}</h3>
      <p>
        {t.skills} · {t.hours || "Unknown"} hours required. Assignment requires
        lead approval and assignee acceptance.
      </p>
      {p.members.map((m) => {
        const r =
          p.allocationOptions
            ?.find((x) => x.id === t.id)
            ?.candidates.find((x) => x.owner === m.id)?.reason ??
          "No verified eligible profile";
        return (
          <Row
            key={m.id}
            title={m.name}
            sub={r || "Eligible · " + remaining(p, m, t.id) + " h remaining"}
            on={
              !r && m.id !== t.owner
                ? () =>
                    send(
                      {
                        type: "delegations",
                        id: t.id,
                        owner: m.id,
                        ...(t.owner ? { previous: t.owner } : {}),
                      },
                      "Approvals",
                    )
                : undefined
            }
          >
            {m.id === t.owner ? "Assigned" : !r ? "Propose" : ""}
          </Row>
        );
      })}
    </>
  );
}
export function Replan({ task: t }: { task: Task }) {
  const { p, send } = useApp(),
    [date, set] = useState(t.date || day(p.zone)),
    [option, choose] = useState("Revise date");
  return (
    <>
      <h3>
        {t.title} · {pretty(t.date)}
      </h3>
      <Tabs
        options={[
          "Keep date",
          "Revise date",
          "Shift successors",
          "Resequence",
          "Ask lead",
        ]}
        value={option}
        set={choose}
      />
      {option === "Revise date" || option === "Shift successors" ? (
        <>
          <Field label="New due date" type="date" value={date} set={set} />
          <p>
            {option === "Shift successors"
              ? "Review the calculated dates in Approvals. Eight-hour weekdays, no holidays. Existing deadlines never move earlier. Unknown estimates stay unscheduled."
              : "Only this task will change on approval. Choose Shift successors to review downstream deadlines."}
          </p>

          <button
            className="primary"
            disabled={!date || date === t.date}
            onClick={() =>
              send({ type: "replans", id: t.id, date, option }, "Approvals")
            }
          >
            {option === "Shift successors"
              ? "Propose downstream changes"
              : "Propose date change"}
          </button>
        </>
      ) : (
        <Alternate task={t} option={option} />
      )}
    </>
  );
}
