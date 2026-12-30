import { MarketResearch } from "./market-research";
import { ScopeMap } from "./planning";
import { GitHubPanel } from "./extensions";
import { Details, VersionDiff } from "./verification";
import { Plus } from "../components/icons";
import { useState } from "react";
import type { Artifact, Kind, Task } from "../services/contracts";
import {
  latest,
  ref,
  refSource,
  uid,
  now,
  lead,
  blank,
  current,
  gates,
  downstream,
} from "../services/domain";
import {
  useApp,
  Panel,
  Tabs,
  Row,
  Empty,
  Field,
  Save,
  Stepper,
  type StepItem,
  stamp,
} from "../components/ui";
export const make = (kind: Kind): Artifact => ({
  id: kind.slice(0, 3).toUpperCase() + "-" + uid().slice(0, 6),
  title: "",
  kind,
  revision: 0,
  source: "",
  body: "",
  at: "",
  author: "",
  approved: false,
  links: [],
});
export function Records({ page }: { page: string }) {
  const { p, show } = useApp(),
    options =
      page === "Requirements"
        ? ["Requirement", "Milestone"]
        : page === "Design & ADRs"
          ? ["ADR", "Document"]
          : page === "Memory"
            ? ["Claim", "Commitment"]
            : ["Test case", "Test result", "Definition of done"],
    [tab, set] = useState(options[0]),
    [query, search] = useState("");
  const list = latest(p.artifacts).filter(
    (a) =>
      a.kind === tab &&
      (a.title + a.body + a.id).toLowerCase().includes(query.toLowerCase()),
  );
  function edit(a: Artifact) {
    show({ name: a.kind, a });
  }
  return (
    <>
      <div className="between">
        <Tabs options={options} value={tab} set={set} />
        <button className="primary" onClick={() => edit(make(tab as Kind))}>
          <Plus size={16} /> New {tab.toLowerCase()}
        </button>
      </div>
      {page === "Requirements" && <MarketResearch key={JSON.stringify([p.id,p.me])} make={make} />}
      <Panel title={tab + " records"}>
        <Field label="Filter records" value={query} set={search} />
        {list.map((a) => (
          <Row
            key={a.id}
            title={a.title}
            sub={
              ref(a) +
              " · " +
              a.links.length +
              " linked · " +
              (a.approved ? "Approved" : "Draft")
            }
            on={() => edit(a)}
          />
        ))}
        {!list.length && <Empty />}
      </Panel>
      {page === "Requirements" && <ScopeMap />}
    </>
  );
}
export function RecordForm({ item }: { item: Artifact }) {
  const { p, send, show } = useApp(),
    [a, set] = useState({ ...item, approved: false }),
    [step, setStep] = useState(0),
    versions = p.artifacts.filter((x) => x.id === a.id),
    old = versions.length > item.revision,
    readOnly = old || current(p).role === "Observer";
  const impacts = p.tasks
    .filter((t) => t.requirement === a.id)
    .flatMap((t) => [t.id, ...downstream(p.tasks, t.id)]);
  const routes = {
    Requirement: "requirements",
    ADR: "adrs",
    "Test case": "tests",
    "Test result": "tests",
    "Definition of done": "tests",
    Document: "documents",
    Milestone: "milestones",
    Claim: "memory",
    Commitment: "memory",
  } as const;
  const type = routes[a.kind];
  const needsDue = ["Milestone", "Commitment"].includes(a.kind);
  const needsOwner = a.kind === "Commitment";
  const needsOutcome = a.kind === "Test result";
  const steps: StepItem[] = [
    {
      label: "Content",
      caption: "Title & body",
      valid:
        readOnly ||
        (!!a.title.trim() && !!a.body.trim() && (!needsOutcome || !!a.outcome)),
      error: needsOutcome
        ? "Enter title, details, and test outcome before continuing."
        : "Enter both a title and details before continuing.",
      content: (
        <fieldset disabled={readOnly} className="step-card">
          <Field
            label="Title"
            required
            value={a.title}
            set={(title) => set({ ...a, title })}
          />
          {a.kind === "Test result" && (
            <>
              <Field
                label="Test outcome"
                required
                options={["", "Pass", "Fail", "Blocked"]}
                value={a.outcome || ""}
                set={(outcome) =>
                  set({
                    ...a,
                    outcome: (outcome || undefined) as Artifact["outcome"],
                  })
                }
              />
              <p className="muted">
                Link one approved test case revision. Manual results are
                recorded evidence, not verified CI or task completion.
              </p>
            </>
          )}
          <Field
            label={
              a.kind === "Requirement"
                ? "Acceptance criteria · one per line"
                : a.kind === "Definition of done"
                  ? "Checklist · one item per line"
                  : a.kind === "ADR"
                    ? "Decision, rationale and alternatives"
                    : a.kind === "Commitment"
                      ? "Owner, due date and conditions"
                      : "Details"
            }
            type="area"
            required
            value={a.body}
            set={(body) => set({ ...a, body })}
          />
        </fieldset>
      ),
    },
    {
      label: "Source & details",
      caption: "Provenance",
      valid:
        readOnly ||
        (!!a.source.trim() &&
          (!needsDue || !!a.due) &&
          (!needsOwner || !!a.owner)),
      error: needsOwner
        ? "Provide source, target date, and commitment owner."
        : needsDue
          ? "Provide both source reference and target date."
          : "Provide an exact source or source ID before continuing.",
      content: (
        <fieldset disabled={readOnly} className="step-card">
          <Field
            label="Exact source or source ID and span"
            type={a.kind === "Document" ? "area" : "text"}
            value={a.source}
            required
            set={(source) => set({ ...a, source })}
          />
          <Details a={a} set={set} />
        </fieldset>
      ),
    },
    {
      label: "Links & approval",
      caption: a.links.length + " linked",
      content: (
        <>
          <fieldset disabled={readOnly} className="step-card">
            <h3>Trace links · {a.links.length}</h3>
            <div className="check-list">
              {[...p.artifacts, ...p.tasks, ...p.history]
                .filter((x) => x.id !== a.id)
                .map((x) => {
                  const key = refSource(x);
                  return (
                    <label className="check-item" key={key}>
                      <input
                        type="checkbox"
                        checked={a.links.includes(key)}
                        onChange={(e) =>
                          set({
                            ...a,
                            links: e.target.checked
                              ? [...a.links, key]
                              : a.links.filter((l) => l !== key),
                          })
                        }
                      />
                      <span>
                        <strong>{key}</strong> · {x.title}
                      </span>
                    </label>
                  );
                })}
            </div>
            {impacts.length > 0 && (
              <p className="syncing">
                Direct and downstream impact ·{" "}
                {[...new Set(impacts)].join(", ")}
              </p>
            )}
            {(lead(p) ||
              (a.kind === "Test result" && current(p).role === "QA")) && (
              <label className="check-item">
                <input
                  type="checkbox"
                  checked={a.approved}
                  onChange={(e) => set({ ...a, approved: e.target.checked })}
                />
                <span>Approve this revision and verify links</span>
              </label>
            )}
          </fieldset>
          <div className="step-summary">
            <div>
              <small>Title</small>
              <strong>{a.title || "Untitled"}</strong>
            </div>
            <div>
              <small>Source</small>
              <strong>{a.source || "Unset"}</strong>
            </div>
            <div>
              <small>Trace links</small>
              <strong>{a.links.length}</strong>
            </div>
            <div>
              <small>Action</small>
              <strong>{a.approved ? "Approve" : "Save draft"}</strong>
            </div>
          </div>
        </>
      ),
    },
    ...(versions.length
      ? [
          {
            label: "Revisions",
            caption: versions.length + " saved",
            content: (
              <div className="step-card">
                <VersionDiff versions={versions} draft={a} />
                {versions.map((x) => (
                  <details key={x.revision}>
                    <summary>
                      v{x.revision} · {x.approved ? "Approved" : "Draft"} ·{" "}
                      {stamp(x.at)}
                    </summary>
                    <pre>
                      {x.title +
                        "\n" +
                        x.body +
                        "\nSource: " +
                        x.source +
                        "\nLinks: " +
                        x.links.join(", ") +
                        [x.due, x.condition, x.alternatives, x.owner, x.outcome]
                          .filter(Boolean)
                          .join(" · ")}
                    </pre>
                  </details>
                ))}
              </div>
            ),
          } satisfies StepItem,
        ]
      : []),
  ];
  return (
    <>
      <div className="dialog-meta">
        <div className="row">
          <span className="badge c0">{ref(item)}</span>
          <span className={"badge " + (item.approved ? "c3" : "c1")}>
            {item.approved ? "Approved" : "Draft"}
          </span>
          {old && <span className="badge c2">Historical version</span>}
        </div>
        {item.kind === "Requirement" && item.approved && !old && lead(p) && (
          <button
            type="button"
            onClick={() => show({ name: "Plan tasks", a: item })}
          >
            Plan tasks
          </button>
        )}
      </div>
      <Stepper
        steps={steps}
        step={step}
        setStep={setStep}
        onSubmit={!readOnly ? () => send({ type, item: a }) : undefined}
        submitLabel={a.approved ? "Approve revision" : "Save draft"}
        canSubmitAny={!!versions.length && !readOnly}
      />
    </>
  );
}
export function Plan({ item: a }: { item: Artifact }) {
  const { p, send } = useApp(),
    [step, setStep] = useState(0),
    allCriteria = a.body
      .split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/)
      .map((s) => s.trim())
      .filter(Boolean),
    covered = p.tasks
      .filter(
        (t) => t.requirement === a.id && t.requirementRevision === a.revision,
      )
      .map((t) => t.criteria.trim()),
    criteria = allCriteria.filter((s) => !covered.includes(s)),
    [items, set] = useState<Task[]>(
      criteria.map((s, i) => ({
        ...blank(p),
        id: "PB-" + (+blank(p).id.slice(3) + i),
        title: s.slice(0, 240),
        criteria: s,
        requirement: a.id,
        ...{ requirementRevision: a.revision },
      })),
    );
  const norm = (s: string) => s.trim().toLowerCase().replace(/\s+/g, " ");
  const gap =
    new Set(allCriteria).size !== allCriteria.length ||
    items.some(
      (t) =>
        !t.title.trim() ||
        p.tasks.some((x) => norm(x.title) === norm(t.title)) ||
        items.filter((x) => norm(x.title) === norm(t.title)).length > 1,
    );
  if (!items.length)
    return (
      <Empty
        text={
          covered.length
            ? "All criteria are already mapped to the approved revision."
            : "Add acceptance criteria to this requirement first."
        }
      />
    );
  const steps: StepItem[] = [
    ...items.map((t, i) => {
      const update = (patch: Partial<Task>) =>
        set(items.map((x) => (x === t ? { ...t, ...patch } : x)));
      const duplicate =
        p.tasks.some((x) => norm(x.title) === norm(t.title)) ||
        items.filter((x) => norm(x.title) === norm(t.title)).length > 1;
      return {
        label: "Task " + (i + 1),
        caption: t.criteria.slice(0, 24),
        valid: !!t.title.trim() && !duplicate,
        error: duplicate
          ? "Task title must be unique across existing and planned tasks."
          : "Enter a task title before continuing.",
        content: (
          <div className="step-card">
            <blockquote>{t.criteria}</blockquote>
            <Field
              label="Task"
              value={t.title}
              set={(title) => update({ title })}
            />
            <div className="pair">
              <Field
                label="Hours · blank if unknown"
                type="number"
                value={t.hours || ""}
                set={(v) => update({ hours: +v || null })}
              />
              <Field
                label="Required skills"
                value={t.skills}
                set={(skills) => update({ skills })}
              />
            </div>
            <h3>Verified predecessors · {t.deps.length}</h3>
            <div className="check-list">
              {p.tasks.map((x) => (
                <label className="check-item" key={x.id}>
                  <input
                    type="checkbox"
                    checked={t.deps.includes(x.id)}
                    onChange={(e) =>
                      update({
                        deps: e.target.checked
                          ? [...t.deps, x.id]
                          : t.deps.filter((id) => id !== x.id),
                      })
                    }
                  />
                  <span>
                    <strong>{x.id}</strong> · {x.title}
                  </span>
                </label>
              ))}
              {!p.tasks.length && <p>No existing tasks</p>}
            </div>
          </div>
        ),
      };
    }),
    {
      label: "Review & submit",
      caption: items.length + " drafts",
      content: (
        <>
          <div className="step-summary">
            <div>
              <small>Criteria mapped</small>
              <strong>
                {items.filter((t) => t.title.trim()).length +
                  (allCriteria.length - criteria.length)}{" "}
                / {allCriteria.length}
              </strong>
            </div>
            <div>
              <small>Total estimate</small>
              <strong>{items.reduce((n, t) => n + (t.hours || 0), 0)} h</strong>
            </div>
            <div>
              <small>Unknown estimates</small>
              <strong>{items.filter((t) => !t.hours).length}</strong>
            </div>
          </div>
          {covered.length > 0 && (
            <p className="syncing">
              {allCriteria.length - criteria.length} criteria already mapped to
              the approved revision.
            </p>
          )}
          <div className="step-card">
            {items.map((t, i) => (
              <div className="gate-pill" key={i}>
                <div>
                  <strong>{t.title || "Untitled"}</strong>
                  <small>
                    {t.skills || "Any skill"} · {t.deps.length} predecessors
                  </small>
                </div>
                <span className="badge c0">
                  {t.hours ? t.hours + " h" : "Unknown"}
                </span>
              </div>
            ))}
          </div>
          {gap && (
            <p className="warning">
              Check duplicate criteria or titles and missing coverage.
            </p>
          )}
        </>
      ),
    },
  ];
  return (
    <>
      <div className="dialog-meta">
        <div className="row">
          <span className="badge c0">{ref(a)}</span>
          <span>
            One draft per criterion. Dates and assignments require separate
            approval.
          </span>
        </div>
      </div>
      <Stepper
        steps={steps}
        step={step}
        setStep={setStep}
        onSubmit={() =>
          send({ type: "plans", items, source: ref(a) }, "Approvals")
        }
        submitLabel="Submit for scope review"
        submitDisabled={gap || !items.length}
      />
    </>
  );
}
export function Evidence() {
  const { p, send } = useApp(),
    [id, set] = useState(p.tasks[0]?.id || ""),
    [kind, choose] = useState("QA"),
    [detail, note] = useState(""),
    [commit, sha] = useState(""),
    [run, build] = useState(""),
    [check, confirmItem] = useState(""),
    [criterion, select] = useState(""),
    [test, assign] = useState(""),
    [outcome, result] = useState("Unknown");
  const task = p.tasks.find((t) => t.id === id),
    scope =
      p.artifacts.find(
        (a) =>
          a.kind === "Requirement" &&
          a.approved &&
          a.id === task?.requirement &&
          a.revision === task?.requirementRevision,
      ) ||
      (!task?.requirementRevision
        ? latest(p.artifacts, true).find((a) => a.id === task?.requirement)
        : undefined),
    definitions = latest(p.artifacts, true).filter(
      (a) => a.kind === "Definition of done",
    ),
    def = definitions.find((a) => "Checklist " + ref(a) === kind);
  if (!task) return <Empty text="Create a task first" />;
  return (
    <Panel title={"Record test result"}>
      {
        <p>
          Use a 40-character lowercase commit SHA and a linked approved test
          case. Release requires verified repository evidence.
        </p>
      }
      <form
        onSubmit={(e) => {
          e.preventDefault();
          send({
            type: "evidence",
            item: {
              id: uid(),
              task: id,
              commit,
              run,
              check: kind.startsWith("Checklist ") ? check : undefined,
              criterion: kind === "QA" ? criterion : undefined,
              test: kind === "QA" ? test : undefined,
              kind,
              detail,
              outcome,
              scope: scope ? ref(scope) : "",
              at: now(),
              revision: task.revision,
            },
          });
        }}
      >
        <Field
          label="Task"
          value={id}
          set={(v) => {
            set(v);
            select("");
            assign("");
          }}
          options={p.tasks.map((t) => [t.id, t.id + " " + t.title])}
        />
        <div className="pair">
          <Field
            label="Evidence"
            value={kind}
            set={(next) => {
              choose(next);
              confirmItem("");
              select("");
              assign("");
            }}
            options={["QA", ...definitions.map((a) => "Checklist " + ref(a))]}
          />
          <Field
            label="Result"
            value={outcome}
            set={result}
            options={["Passed", "Failed", "Unknown"]}
          />
        </div>
        <div className="pair">
          <Field label="Commit reference" value={commit} set={sha} required />
          <Field label="Run ID" value={run} set={build} required />
        </div>
        {kind.startsWith("Checklist ") && def && (
          <Field
            label="Checklist item"
            value={check}
            options={[
              ["", "Select item"],
              ...def.body.split("\n").filter((x) => x.trim()),
            ]}
            set={confirmItem}
            required
          />
        )}
        {kind === "QA" && scope && (
          <>
            <Field
              label="Criterion verified"
              value={criterion}
              options={[
                ["", "Select criterion"],
                ...scope.body.split("\n").filter(Boolean),
              ]}
              set={select}
              required
            />
            <Field
              label="Test case version"
              value={test}
              options={[
                ["", "Select a linked test case"],
                ...latest(p.artifacts, true)
                  .filter(
                    (a) =>
                      a.kind === "Test case" && a.links.includes(ref(scope)),
                  )
                  .map((a) => [ref(a), a.title] as [string, string]),
              ]}
              set={assign}
            />
          </>
        )}
        <Field
          required
          label={"Result notes and evidence"}
          value={detail}
          set={note}
        />
        {!scope && (
          <p className="warning">
            Link the task to an approved requirement first.
          </p>
        )}
        <Save
          disabled={
            !scope || !/^[a-f0-9]{40}$/.test(commit) || (kind === "QA" && !test)
          }
        >
          {"Record result"}
        </Save>
      </form>
    </Panel>
  );
}
export function Testing() {
  const { p } = useApp();
  return (
    <>
      <Records page="Testing" />
      <GitHubPanel />
      <div className="columns">
        <Panel title="Release checklist">
          <p>
            {
              p.tasks.filter((t) => Object.values(gates(p, t)).every(Boolean))
                .length
            }{" "}
            of {p.tasks.length} tasks meet evidence gates. Human release
            authorization is external.
          </p>
          {p.tasks.map((t) => (
            <details key={t.id}>
              <summary>
                {t.id} · {t.title} · {t.status}
              </summary>
              {p.events
                .filter((e) => e.task === t.id)
                .map((e) => (
                  <Row
                    key={e.id}
                    title={[e.origin, e.kind, e.outcome]
                      .filter(Boolean)
                      .join(" · ")}
                    sub={[
                      e.revision !== t.revision
                        ? "Historical task revision"
                        : "",
                      e.repository,
                      e.scope,
                      "r" + e.revision,
                      e.commit,
                      e.run,
                      e.check,
                      e.criterion,
                      e.test,
                      e.detail,
                    ]
                      .filter(Boolean)
                      .join(" · ")}
                  />
                ))}

              {Object.entries(gates(p, t)).map(([k, v]) => (
                <p key={k}>
                  {k} · {v ? "Passed" : "Unresolved"}
                </p>
              ))}
            </details>
          ))}
        </Panel>
        <div>{(lead(p) || current(p).role === "QA") && <Evidence />}</div>
      </div>
    </>
  );
}
