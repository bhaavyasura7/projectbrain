import { currentSources } from "../services/blockers";
import { StandupAnalysis } from "./standup-analysis";
import { WorkDrafts } from "./work-drafts";
import { workDrafts } from "../services/work-drafts";
import { DeliveryWatch } from "./delivery-watch";
import { standupPlan, type PlanItem } from "../services/standup-plan";
import { StandupPlan } from "./standup-plan";
import { BlockerAgent } from "./blocker-agent";
import { Details } from "./verification";
import { useState } from "react";
import {
  AudioLines,
  Plus,
  ListChecks,
  CalendarClock,
  UserRoundPlus,
  ArrowRightLeft,
  TriangleAlert,
  CircleCheckBig,
  Layers,
  ChevronRight,
  CalendarDays,
} from "../components/icons";
import type {
  Proposal,
  Task,
  Stage,
  ExtractionCandidate,
  CandidateAction,
  ScopePlan,
} from "../services/contracts";
import { stages } from "../services/contracts";
import {
  open,
  day,
  current,
  lead,
  blank,
  refSource,
  eligibility,
} from "../services/domain";
import {
  useApp,
  Panel,
  Row,
  Empty,
  Tabs,
  Field,
  person,
} from "../components/ui";
export function Today() {
  const { p, go, show } = useApp(),
    me = current(p),
    today = day(p.zone),
    pending = p.proposals.filter(open);
  const statements = standupPlan(p).filter(
    (item) =>
      item.step === "review" || (item.step === "resolve" && !item.task.owner),
  );
  const drafts = workDrafts(p);
  const reviewCount = statements.length + drafts.length;
  const stats = [
    [
      "Active tasks",
      p.tasks.filter((t) => !["Done", "Draft"].includes(t.status)).length,
      Layers,
      "Board",
    ],
    [
      reviewCount ? "Pending reviews" : "Pending approvals",
      pending.length + reviewCount,
      ListChecks,
      "Approvals",
    ],
    [
      "Blockers",
      p.tasks.filter((t) => t.status === "Blocked").length,
      TriangleAlert,
      "Inbox",
    ],
    [
      "Completed",
      p.tasks.filter((t) => t.status === "Done").length,
      CircleCheckBig,
      "Board",
    ],
  ] as const;
  const hour = Number(
    new Intl.DateTimeFormat("en-GB", {
      timeZone: p.zone,
      hour: "2-digit",
    }).format(new Date()),
  );
  return (
    <>
      <div className="hero">
        <div className="date">
          <CalendarDays size={15} />
          {new Date(today + "T12:00").toLocaleDateString("en-US", {
            weekday: "long",
            month: "long",
            day: "numeric",
          })}
        </div>
        <h1>
          Good {hour < 12 ? "morning" : hour < 17 ? "afternoon" : "evening"},{" "}
          {me.name.split(" ")[0]}.
        </h1>
        <p>
          {pending.length || reviewCount
            ? "You have " +
              [
                pending.length &&
                  pending.length +
                    (pending.length === 1 ? " proposal" : " proposals"),
                reviewCount &&
                  reviewCount +
                    (reviewCount === 1
                      ? " standup update"
                      : " standup updates"),
              ]
                .filter(Boolean)
                .join(" and ") +
              " to review."
            : "Your review queue is clear."}{" "}
          Here’s what’s happening today.
        </p>
        <div className="row">
          <button
            className="primary"
            onClick={() => show({ name: "New standup" })}
          >
            <AudioLines size={18} />
            New standup
          </button>
          {lead(p) && (
            <button
              className="glass"
              onClick={() => show({ name: "New task", t: blank(p) })}
            >
              <Plus size={18} />
              New task
            </button>
          )}
        </div>
      </div>
      <div className="stats">
        {stats.map(([title, count, Icon, page], i) => (
          <button key={title} onClick={() => go(page)}>
            <span className={"tile c" + i}>
              <Icon />
            </span>
            <span>
              <small>{title}</small>
              <strong>{count}</strong>
            </span>
          </button>
        ))}
      </div>
      <DeliveryWatch />
      <BlockerAgent />
      <div className="columns">
        <div>
          <Panel title="Needs your review" link="Approvals">
            {drafts.slice(0, 3).map(({ candidate, title, source }) => (
              <Row
                key={candidate.id}
                title={title}
                sub={source + " · line " + candidate.line}
                on={() => go("Approvals", candidate.id)}
              >
                <span className="badge c2">Review new task</span>
              </Row>
            ))}
            {statements.slice(0, 3).map(({ candidate, task }) => (
              <Row
                key={candidate.id}
                title={task.id + " · " + task.title}
                sub={[
                  candidate.speaker || "Unknown speaker",
                  candidate.kind,
                  candidate.due,
                ]
                  .filter(Boolean)
                  .join(" · ")}
                on={() => go("Approvals", candidate.id)}
              >
                <span className="badge c2">Review statement</span>
              </Row>
            ))}
            {pending.slice(0, 3).map((q) => (
              <ProposalRow key={q.id} q={q} />
            ))}
            {!pending.length && !reviewCount && <Empty text="All caught up" />}
          </Panel>
          <Panel title="Open blockers" link="Inbox">
            {p.tasks
              .filter((t) => t.status === "Blocked")
              .map((t) => (
                <Row
                  key={t.id}
                  title={t.title}
                  sub={t.id + " · " + person(p, t.owner)}
                  on={() => show({ name: "Task details", t })}
                >
                  <span className="badge c2">Blocked</span>
                </Row>
              ))}
            {!stats[2][1] && <Empty text="No blockers" />}
          </Panel>
        </div>
        <div>
          <Panel
            title="Today’s agenda"
            action={
              <button
                className="icon"
                onClick={() => go("Calendar")}
                aria-label="Calendar"
              >
                <CalendarDays size={18} />
              </button>
            }
          >
            {p.agenda.map((x, i) => (
              <button
                className="event"
                key={x.time}
                onClick={() => go("Calendar")}
              >
                <time>{x.time}</time>
                <i className={"c" + i} />
                <span>
                  {x.title}
                  <small>{x.detail}</small>
                </span>
              </button>
            ))}
            {p.tasks
              .filter((t) => t.date === today)
              .map((t) => (
                <Row
                  key={t.id}
                  title={t.title}
                  sub="Due today"
                  on={() => show({ name: "Task details", t })}
                />
              ))}
            {!p.agenda.length && !p.tasks.some((t) => t.date === today) && (
              <Empty text="Nothing scheduled" />
            )}
          </Panel>
          <Panel title="Latest activity" link="Audit & runs">
            {p.audit.slice(0, 3).map((x) => (
              <Row key={x.at} title={x.action} sub={x.actor} />
            ))}
          </Panel>
        </div>
      </div>
    </>
  );
}
function ProposalRow({ q }: { q: Proposal }) {
  const { show } = useApp(),
    k = q.patch.owner ? 1 : q.patch.date ? 0 : 2,
    Icon = [CalendarClock, UserRoundPlus, ArrowRightLeft][k];
  return (
    <button
      className="line proposal"
      onClick={() => show({ name: "Review proposal", q })}
    >
      <span className={"tile c" + [1, 3, 0][k]}>
        <Icon />
      </span>
      <span className="grow">
        <strong>{q.title}</strong>
        <small>
          {q.task || "Unknown"} ·{" "}
          {q.source.startsWith("SU-") ? "Daily standup" : q.reason}
        </small>
      </span>
      <span className="review">
        {q.status === "Pending" ? "Review" : q.status}
        <ChevronRight size={14} />
      </span>
    </button>
  );
}
const decisionLabels: Record<CandidateAction, string> = {
  draft: "Created draft task",
  clarify: "Request clarification",
  reject: "Reject candidate",
  record: "Record reported statement",
  propose: "Create status proposal",
  commit: "Record confirmed commitment",
  resolve: "Record commitment fulfilled",
};

function CandidateReviewControls({
  candidate,
}: {
  candidate: ExtractionCandidate;
}) {
  const { p, send, busy } = useApp();
  const [action, choose] = useState<CandidateAction | "">("");
  const [note, setNote] = useState("");
  const [owner, setOwner] = useState("");
  const [due, setDue] = useState(candidate.due || "");
  const [condition, setCondition] = useState(candidate.condition || "");
  const actions: CandidateAction[] = (candidate.actions || []).filter((a) => a !== "draft");
  if (!lead(p) || !actions.length || !candidate.reviewHash) return null;
  return (
    <form
      onSubmit={async (e) => {
        e.preventDefault();
        if (!action || !actions.includes(action) || !note.trim()) return;
        if (
          await send({
            type: "candidateReview",
            id: candidate.id,
            revision: candidate.reviewRevision || 0,
            hash: candidate.reviewHash!,
            action,
            note,
            ...(action === "commit" ? { owner, due, condition } : {}),
          })
        ) {
          choose("");
          setNote("");
        }
      }}
    >
      <Field
        label="Human review action"
        required
        value={action}
        set={(value) => choose(value as CandidateAction | "")}
        options={[
          ["", "Choose a review action"],
          ...actions.map((a) => [a, decisionLabels[a]] as [string, string]),
        ]}
      />
      {action === "propose" && (
        <p>
          Creates a separate approval for{" "}
          {candidate.kind === "done" ? "In review (not Done)" : "Blocked"}. Task
          remains unchanged until approval.
        </p>
      )}
      {action === "commit" && (
        <>
          <p>
            Confirm with the person, enter the actual commitment date and
            preserve any condition. This does not assign or complete a task.
          </p>
          <Field
            label="Confirmed commitment owner"
            required
            value={owner}
            set={setOwner}
            options={[
              ["", "Select confirmed owner"],
              ...p.members
                .filter((m) => m.active && m.role !== "Observer")
                .map((m) => [m.id, m.name] as [string, string]),
            ]}
          />
          <Field
            label="Confirmed due date"
            required
            type="date"
            value={due}
            set={setDue}
          />
          <Field
            label="Confirmed condition"
            type="area"
            required={!!candidate.condition}
            value={condition}
            set={setCondition}
          />
        </>
      )}
      {action === "resolve" && (
        <p>
          Records fulfillment of this commitment only. Task completion still
          requires verified evidence.
        </p>
      )}
      <Field
        label={
          action === "clarify"
            ? "Clarification question"
            : "Review rationale or confirmation evidence"
        }
        type="area"
        required
        value={note}
        set={setNote}
      />
      <button
        className="primary"
        type="submit"
        disabled={
          busy ||
          !action ||
          !actions.includes(action) ||
          !note.trim() ||
          (action === "commit" &&
            (!owner || !due || (!!candidate.condition && !condition.trim())))
        }
      >
        Save human review
      </button>
    </form>
  );
}

export function ExtractionReview({
  source = "",
  plan = [],
}: {
  source?: string;
  plan?: PlanItem[];
}) {
  const { p, refresh } = useApp();

  const batches = (p.extractions || []).filter(
    (b) => !source || source === b.source,
  );
  const applied = new Set(
    plan.filter((i) => i.applied).map((i) => i.candidate.id),
  );
  const pending = (p.jobs || []).filter(
    (j) => j.source === "source.extract" && j.status !== "Complete",
  );
  return (
    <Panel
      title="Standup extraction candidates"
      action={<button onClick={refresh}>Refresh extraction</button>}
    >
      <p>
        Suggestions do not change tasks, assignments or project memory.
        Check each quote and the extraction method before approving changes.
      </p>
      {pending.length > 0 && <small>Extraction jobs across this project</small>}
      {pending.map((j) => (
        <Row key={j.id} title={j.status} sub={j.detail} />
      ))}
      {batches.map((batch) => (
        <section key={batch.source} className="subcard">
          <strong>
            {batch.source} · {batch.stale ? "Historical · stale" : "Review"} ·{" "}
            {batch.method}
          </strong>
          {batch.abstainReason && <p>{batch.abstainReason}</p>}
          {(batch.truncated || batch.rejected > 0) && (
            <p className="warning">
              Incomplete extraction · {batch.rejected} invalid citations
              rejected
              {batch.truncated
                ? " · source exceeds local extraction bounds"
                : ""}
              . Review the original.
            </p>
          )}
          {batch.candidates.map((c) => (
            <details id={"candidate-" + c.id} key={c.id}>
              <summary>
                {c.kind === "done" ? "Reported done" : c.kind} ·{" "}
                {c.task || "Unmatched"} ·{" "}
                {applied.has(c.id) ? "Applied · original statement" : c.status}
              </summary>
              <blockquote>{c.quote}</blockquote>
              <p>
                Line {c.line} · span {c.start}–{c.end} ·{" "}
                {c.speaker || "Unknown speaker"} · {c.time || "Unknown time"}
              </p>
              {c.task && (
                <p>
                  Exact task reference: {c.task}@{c.taskRevision}
                </p>
              )}
              {c.due && <p>Candidate due date: {c.due}</p>}
              {c.condition && <p>Condition: {c.condition}</p>}
              {c.reasons.map((reason) => (
                <p key={reason}>{reason}</p>
              ))}
              {(c.reviews || []).map((r) => (
                <section className="subcard" key={r.revision}>
                  <strong>
                    Review r{r.revision} · {decisionLabels[r.action]}
                  </strong>
                  <p>{r.note}</p>
                  <p>
                    By {person(p, r.reviewer)}
                    {r.owner ? " · confirmed owner: " + person(p, r.owner) : ""}
                    {r.due ? " · due " + r.due : ""}
                  </p>
                  {r.condition && <p>Condition: {r.condition}</p>}
                  {r.proposalId && (
                    <p>Separate task proposal · {r.proposalId}</p>
                  )}
                </section>
              ))}
              <CandidateReviewControls
                key={c.id + ":" + (c.reviewRevision || 0)}
                candidate={c}
              />
            </details>
          ))}
        </section>
      ))}
      {!batches.length && !pending.length && (
        <Empty text="No extraction candidates. Queue a standup from Source history." />
      )}
    </Panel>
  );
}
export function Queue({ initialSource = "" }: { initialSource?: string }) {
  const { p, service } = useApp(),
    latest = currentSources(p),
    [tab, set] = useState("Open"),
    [source, filter] = useState(initialSource),
    selected = latest.get(source),
    items = p.proposals.filter(
      (q) =>
        (!source || q.source === source) &&
        (tab === "Open"
          ? open(q)
          : tab === "My assignments"
            ? q.patch.owner === p.me && q.status === "Awaiting acceptance"
            : !open(q)),
    );
  const plan = standupPlan(p).filter(
    (i) => !source || refSource(i.source) === source,
  );
  return (
    <>
      <Tabs
        options={["Open", "My assignments", "History"]}
        value={tab}
        set={set}
      />
      <Field
        label="Group by source"
        options={[
          ["", "All sources"],
          ...new Set(
            [
              ...latest.keys(),
              ...p.proposals.map((q) => q.source),
              ...(p.extractions ?? []).map((batch) => batch.source),
              ...(p.scopePlans ?? []).map((plan) => plan.source),
            ].filter(Boolean),
          ),
        ]}
        value={source}
        set={filter}
      />
      {tab === "Open" && selected && (
        <section className="panel" aria-label="Selected transcript">
          <div className="between">
            <strong>{selected.kind === "checkins" ? "Check-in" : "Standup"} · {selected.date}</strong>
            <button type="button" onClick={() => filter("")}>Show all sources</button>
          </div>
          <details>
            <summary>Read original transcript</summary>
            <blockquote style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              {selected.text}
            </blockquote>
          </details>
          {current(p).role === "Owner" && service?.analyze && (
            <StandupAnalysis key={source + "-" + p.version} source={selected} />
          )}
        </section>
      )}
      {tab === "Open" && <WorkDrafts source={source} />}
      {tab === "Open" && <StandupPlan items={plan} />}
      <ExtractionReview source={source} plan={plan} />
      {tab !== "My assignments" && (
        <ScopePlanReview source={source} history={tab === "History"} />
      )}
      <Panel
        title={items.length + (items.length === 1 ? " proposal" : " proposals")}
      >
        {items.map((q) => (
          <ProposalRow q={q} key={q.id} />
        ))}
        {!items.length && <Empty />}
      </Panel>
    </>
  );
}
export function Review({ item: q }: { item: Proposal }) {
  const { p, send, busy } = useApp(),
    t = p.tasks.find((t) => t.id === q.task),
    [edit, toggle] = useState(false),
    [patch, set] = useState(q.patch),
    [reason, note] = useState(q.reason),
    [target, select] = useState(q.task),
    [record, update] = useState(q.record),
    [decline, explain] = useState("");
  const action = (op: "edit" | "reject" | "approve" | "accept" | "rebuild") =>
    send({
      type: "proposals",
      op,
      id: q.id,
      hash: q.hash,
      revision: q.revision,
      ...(op === "edit"
        ? { patch, reason, target, record }
        : op === "reject"
          ? { reason: decline }
          : {}),
    });
  const display = (k: string, x: unknown) =>
    k === "owner" ? person(p, String(x)) : String(x ?? "") || "Unknown";
  const assignee = p.members.find((m) => m.id === q.patch.owner),
    conflict =
      q.status === "Stale"
        ? "State changed"
        : q.guards?.some(
              (g) =>
                !p.tasks.some(
                  (t) =>
                    t.id === g.task &&
                    t.date === g.date &&
                    t.revision === g.revision,
                ),
            )
          ? "Verify predecessor approvals first"
          : assignee && t && !q.assignment
            ? eligibility(p, t, assignee)
            : "";
  return (
    <>
      <h3>{q.title}</h3>
      <p>
        {q.status} · {q.task} · task r{q.expected} · proposal r{q.revision} ·
        expires {q.expires}
      </p>
      {!!q.guards?.length && (
        <p>
          Required predecessors ·{" "}
          {q.guards
            .map(
              (g) => g.task + " r" + g.revision + " · " + (g.date || "Unknown"),
            )
            .join(", ")}
        </p>
      )}
      {q.record && <p>After approval · {q.record.kind} in project memory</p>}
      <div className="diff">
        <b>Field</b>
        <b>Before</b>
        <b>After</b>
        {Object.keys(q.patch)
          .filter((k) => !["revision", "id"].includes(k))
          .map((key) => {
            const k = key as keyof Task;
            return (
              <div className="contents" key={k}>
                <span>{key}</span>
                <span>{display(k, (q.before || t)?.[k])}</span>
                <strong>{display(k, q.patch[k])}</strong>
              </div>
            );
          })}
      </div>
      {q.record && (
        <blockquote>
          {q.record.body} {q.record.owner && person(p, q.record.owner)}{" "}
          {q.record.due}
        </blockquote>
      )}
      {q.rationale && <p>Rejection · {q.rationale}</p>}
      <details>
        <summary>Approval preconditions</summary>
        <p>
          Project {p.name} · exact revision {q.revision} · {q.hash}
        </p>
        {q.profile && <p>Availability revision {q.profile}</p>}
        {q.approver && <p>Approved by {person(p, q.approver)}</p>}
        {q.parent && <p>Supersedes {q.parent}</p>}
      </details>
      {q.impact && (
        <section className="subcard">
          <h3>Downstream deadlines</h3>
          <p>Eight-hour weekdays. Unknown dates stay unchanged.</p>
          {q.impact.map((x) => (
            <Row
              key={x.task}
              title={x.task + " · r" + x.revision}
              sub={
                (x.before || "Unknown") +
                " → " +
                (x.after || "Unknown") +
                " · after " +
                x.deps.join(", ")
              }
            />
          ))}
          {!q.impact.length && <p>No successors</p>}
        </section>
      )}
      <h3>Evidence</h3>
      <p>
        {q.reason} · {q.source || "Project state r" + q.expected}
      </p>
      {q.quote && <blockquote>{q.quote}</blockquote>}
      {p.sources
        .filter((s) => s.id + "@" + s.revision === q.source)
        .map((s) => (
          <details key={s.id}>
            <summary>View original source · {s.date}</summary>
            <pre>{s.text}</pre>
          </details>
        ))}
      <p>
        Requires{" "}
        {q.status === "Awaiting acceptance"
          ? "assignee acceptance"
          : "Owner or Lead" + (assignee ? " and assignee acceptance" : "")}
        . {conflict || "No detected conflicts."}
      </p>
      {edit ? (
        <>
          {!q.task && !q.record && (
            <Field
              label="Match task"
              value={target}
              set={select}
              options={[
                ["", "Select a task"],
                ...p.tasks.map(
                  (t) => [t.id, t.id + " · " + t.title] as [string, string],
                ),
              ]}
            />
          )}
          {record ? (
            <>
              <Field
                label="Reviewed statement"
                type="area"
                value={record.body}
                set={(body) => update({ ...record, body })}
              />
              <Details locked a={record} set={update} />
            </>
          ) : patch.deps && !patch.title ? (
            <p>
              To change the sequence, reject this revision and use Replan on the
              task.
            </p>
          ) : patch.title !== undefined ? (
            <Field
              label="Title"
              value={patch.title}
              set={(title) => set({ ...patch, title })}
            />
          ) : patch.owner ? (
            <Field
              label="Owner"
              options={p.members.map((m) => [m.id, m.name])}
              value={patch.owner}
              set={(owner) => set({ owner })}
            />
          ) : patch.date ? (
            <Field
              label="Due date"
              type="date"
              value={patch.date}
              set={(date) => set({ date })}
            />
          ) : (
            <Field
              label="Status"
              value={patch.status || ""}
              options={[...stages]}
              set={(status) => set({ status: status as Stage })}
            />
          )}
          <Field
            label="Review reason or clarification"
            value={reason}
            set={note}
          />
          <button
            disabled={(!target && !q.record) || busy || !reason.trim()}
            className="primary"
            onClick={() => action("edit")}
          >
            Save new revision
          </button>
        </>
      ) : (
        <>
          <div className="row">
            {lead(p) && q.status === "Pending" && (
              <button
                className="primary"
                disabled={busy || !!conflict}
                onClick={() => action("approve")}
              >
                Approve
              </button>
            )}
            {q.patch.owner === p.me && q.status === "Awaiting acceptance" && (
              <button
                className="primary"
                disabled={busy || !!conflict}
                onClick={() => action("accept")}
              >
                Accept assignment
              </button>
            )}
            {lead(p) &&
              !q.impact &&
              !q.evidence &&
              !q.assignment &&
              open(q) && <button onClick={() => toggle(true)}>Edit</button>}
            {lead(p) &&
              !q.impact &&
              !q.evidence &&
              !q.assignment &&
              ["Stale", "Expired", "Failed"].includes(q.status) && (
                <button onClick={() => action("rebuild")}>Rebuild</button>
              )}
            {open(q) &&
              (lead(p) ||
                (q.patch.owner === p.me &&
                  (!q.assignment || q.status === "Awaiting acceptance"))) && (
                <button className="danger" onClick={() => action("reject")}>
                  Reject
                </button>
              )}
          </div>
          {open(q) &&
            (lead(p) ||
              (q.patch.owner === p.me &&
                (!q.assignment || q.status === "Awaiting acceptance"))) && (
              <Field
                label="Reason for rejection (optional)"
                value={decline}
                set={explain}
              />
            )}
        </>
      )}
    </>
  );
}

function ScopePlanCard({ plan }: { plan: ScopePlan }) {
  const { p, send, busy } = useApp();
  const [note, setNote] = useState("");
  const pending = plan.status === "Pending";
  return (
    <details className="subcard">
      <summary>
        {plan.source} · {plan.items.length} draft tasks · {plan.status}
      </summary>
      <p>
        Coverage: {plan.coverage} criteria ·{" "}
        {plan.items.reduce((n, t) => n + (t.hours || 0), 0)} estimated hours ·{" "}
        {plan.items.filter((t) => t.hours === null).length} unknown estimates
      </p>
      {plan.items.map((t) => (
        <section key={t.id}>
          <strong>
            {t.id} · {t.title}
          </strong>
          <p>{t.criteria}</p>
          <small>
            {t.skills || "Skills unspecified"} · {t.hours ?? "Unknown"} hours ·{" "}
            {t.deps.join(", ") || "No predecessors"}
          </small>
        </section>
      ))}
      {plan.rationale && <p>{plan.rationale}</p>}
      {pending && lead(p) && (
        <>
          <p>Approval creates unassigned, undated Draft tasks only.</p>
          <Field
            label="Scope review rationale"
            value={note}
            set={setNote}
            type="area"
          />
          <div className="row">
            <button
              disabled={busy || !note.trim()}
              className="primary"
              onClick={() =>
                send({
                  type: "planReview",
                  id: plan.id,
                  hash: plan.hash,
                  action: "approve",
                  note,
                })
              }
            >
              Approve scope plan
            </button>
            <button
              disabled={busy || !note.trim()}
              onClick={() =>
                send({
                  type: "planReview",
                  id: plan.id,
                  hash: plan.hash,
                  action: "reject",
                  note,
                })
              }
            >
              Reject scope plan
            </button>
          </div>
        </>
      )}
    </details>
  );
}

function ScopePlanReview({
  history,
  source,
}: {
  history: boolean;
  source: string;
}) {
  const { p } = useApp();

  const plans = (p.scopePlans || []).filter(
    (plan) =>
      (!source || plan.source === source) &&
      (history ? plan.status !== "Pending" : plan.status === "Pending"),
  );
  return (
    <Panel title="Scope plans">
      {plans.map((plan) => (
        <ScopePlanCard key={plan.id} plan={plan} />
      ))}
      {!plans.length && <Empty text="No scope plans in this view" />}
    </Panel>
  );
}
