import { Operations } from "./operations";
import { Allocation, Questions, download } from "./planning";
import { Invitations } from "./access";
import { Extensions } from "./extensions";
import { useState } from "react";
import {
  useApp,
  Panel,
  Row,
  Empty,
  Field,
  Save,
  stamp,
  Tabs,
} from "../components/ui";
import { roles, type Member, type Role } from "../services/contracts";
import { current, remaining, lead, report, risks } from "../services/domain";
export function Admin({ page }: { page: string }) {
  const { p, show, send, go, service, refresh } = useApp(),
    owner = current(p).role === "Owner",
    observer = current(p).role === "Observer",
    [policy, set] = useState(p.policy),
    [tab, choose] = useState("Audit"),
    [retentionNote, setRetentionNote] = useState(""),
    [retentionBusy, setRetentionBusy] = useState(false);
  if (page === "Team capacity")
    return (
      <>
        <Panel
          title="Declared availability"
          action={
            owner && (
              <button
                className="primary"
                onClick={() => show({ name: "Invite member" })}
              >
                Invite member
              </button>
            )
          }
        >
          {p.members.map((m) => (
            <Row
              key={m.id}
              title={m.name + " · " + m.role}
              sub={
                m.skills + " · " + m.from + " to " + m.to + " · r" + m.revision
              }
              on={
                owner || m.id === p.me
                  ? () => show({ name: "Capacity profile", m })
                  : undefined
              }
            >
              <span className="badge c0">
                {!m.active
                  ? "Revoked"
                  : m.verified && m.consent
                    ? remaining(p, m) + " h free"
                    : "Unreviewed"}
              </span>
            </Row>
          ))}
          <Invitations />
        </Panel>
        <Allocation />
      </>
    );
  if (page === "Inbox") {
    const list = risks(p);
    return (
      <Panel
        title="Notifications"
        action={
          <button onClick={() => send({ type: "notifications", ids: list })}>
            Mark all read
          </button>
        }
      >
        <Questions />
        <button
          onClick={async () => {
            if (service?.digestText) {
              try {
                download(
                  "notification-digest.txt",
                  await service.digestText(p.id),
                );
                return;
              } catch {
                /* fall back to client digest if offline */
              }
            }
            download("notification-digest.txt", list.join("\n"));
          }}
        >
          Download digest
        </button>
        {list.map((x) => (
          <Row
            key={x}
            title={x}
            sub={p.read.includes(x) ? "Read" : "Unread"}
            on={() => {
              if (x.startsWith("Daily summary ·")) return go("Today");
              const q = p.proposals.find((q) => x.includes(q.id.slice(0, 6))),
                t = p.tasks.find((t) => x.includes(t.id + " "));
              if (q) show({ name: "Review proposal", q });
              else if (t) show({ name: "Task details", t });
              else
                go(
                  x.startsWith("Milestone")
                    ? "Requirements"
                    : "Memory & evidence",
                );
            }}
          />
        ))}
        {!list.length && <Empty />}
      </Panel>
    );
  }
  if (page === "Reports")
    return (
      <>
        {!observer && (
          <Panel
            title="Current snapshot"
            action={
              lead(p) && (
                <button onClick={() => send({ type: "reports" })}>
                  Save report draft
                </button>
              )
            }
          >
            <pre>{report(p)}</pre>
          </Panel>
        )}
        <Panel title="Saved reports">
          {p.reports
            .filter((r) => !observer || r.approved)
            .map((r) => (
              <details key={r.at}>
                <summary>
                  {stamp(r.at)} · {r.approved ? "Approved" : "Draft"}
                </summary>
                <pre>{r.text}</pre>
                {!r.approved && lead(p) && (
                  <button
                    onClick={() => send({ type: "reports", approve: r.at })}
                  >
                    Approve report
                  </button>
                )}
              </details>
            ))}
          {!p.reports.some((r) => !observer || r.approved) && <Empty />}
        </Panel>
      </>
    );
  if (page === "Audit & runs")
    return (
      <>
        {!observer && (
          <Tabs
            options={["Audit", "Agent runs", "Recovery"]}
            value={tab}
            set={choose}
          />
        )}
        {tab === "Recovery" && !observer ? (
          <Operations />
        ) : (
          <Panel title={observer ? "Audit summaries" : tab}>
            {tab === "Audit"
              ? p.audit.map((a, i) => (
                  <Row
                    key={i}
                    title={observer ? a.action.split(" ")[0] : a.action}
                    sub={(observer ? "" : a.actor + " · ") + stamp(a.at)}
                  />
                ))
              : p.runs.map((r, i) => (
                  <Row
                    key={i}
                    title={r.result}
                    sub={[
                      stamp(r.at),
                      r.model,
                      r.prompt,
                      r.tokens + " tokens",
                      r.calls + " calls",
                      r.latency + " ms",
                      r.retries + " retries",
                    ].join(" · ")}
                  />
                ))}
            {!(tab === "Audit" ? p.audit : p.runs).length && <Empty />}
          </Panel>
        )}
      </>
    );
  return (
    <div className="columns">
      <div>
        <Panel title="Usage and policy">
          <p>
            {p.name} · {p.zone} ·{" "}
            {policy.paused ? "Automation paused" : "Server policy"} ·{" "}
            {policy.monthly_inr === 0
              ? "No paid calls"
              : policy.sarvamApproved
                ? "Sarvam test enabled"
                : "Provider approval required"}
          </p>
          <form
            onSubmit={(e) => {
              e.preventDefault();
              send({ type: "budget", policy });
            }}
          >
            <fieldset disabled={!owner}>
              <div className="pair">
                {(
                  [
                    "monthly_inr",
                    "calls",
                    "tokens",
                    "runCalls",
                    "runTokens",
                    "retention",
                  ] as const
                ).map((k, i) => (
                  <Field
                    key={k}
                    label={
                      [
                        "Monthly budget (₹)",
                        "Project calls",
                        "Project tokens",
                        "Calls per run",
                        "Tokens per run",
                        "Retention (days)",
                      ][i]
                    }
                    value={policy[k]}
                    set={(v) => set({ ...policy, [k]: +v })}
                    required
                    type="number"
                  />
                ))}
              </div>
              {
                <label>
                  <input
                    type="checkbox"
                    disabled={policy.monthly_inr <= 0}
                    checked={policy.monthly_inr > 0 && !!policy.sarvamApproved}
                    onChange={(e) =>
                      set({ ...policy, sarvamApproved: e.target.checked })
                    }
                  />
                  Enable owner-initiated Sarvam requests. Standups and brief
                  questions require a separate preview and consent for each
                  request. Set a positive monthly budget first. Saving makes no
                  API call.
                </label>
              }
              <label>
                <input
                  type="checkbox"
                  checked={policy.paused}
                  onChange={(e) => set({ ...policy, paused: e.target.checked })}
                />
                Pause automation (kill switch)
              </label>
              <Save />
            </fieldset>
          </form>
        </Panel>
        {owner && (
          <Panel title="Project data">
            <p>
              {"Review or purge sources older than the " +
                p.policy.retention +
                "-day retention window."}
            </p>
            <div className="row">
              <button
                onClick={async () => {
                  try {
                    const url = URL.createObjectURL(await service.export(p.id));
                    const a = document.createElement("a");
                    a.href = url;
                    a.download = "project.json";
                    a.click();
                    setTimeout(() => URL.revokeObjectURL(url), 1000);
                  } catch {
                    alert("Export unavailable");
                  }
                }}
              >
                Export JSON
              </button>
              {service?.retentionPreview && (
                <button
                  disabled={retentionBusy}
                  onClick={async () => {
                    setRetentionBusy(true);
                    setRetentionNote("");
                    try {
                      const res = await service.retentionPreview!(p.id);
                      setRetentionNote(
                        res.expired_count
                          ? res.expired_count +
                              " expired source versions eligible before " +
                              res.cutoff
                          : "No sources older than " + res.cutoff,
                      );
                    } catch {
                      setRetentionNote("Retention preview unavailable");
                    } finally {
                      setRetentionBusy(false);
                    }
                  }}
                >
                  Preview expired sources
                </button>
              )}
              {service?.retentionPurge && (
                <button
                  className="danger"
                  disabled={retentionBusy || p.policy.paused}
                  onClick={async () => {
                    if (
                      !confirm(
                        "Permanently purge all sources older than " +
                          p.policy.retention +
                          " days and redact derived records?",
                      )
                    )
                      return;
                    setRetentionBusy(true);
                    setRetentionNote("");
                    try {
                      const res = await service.retentionPurge!(
                        p.id,
                        p.version,
                      );
                      setRetentionNote(
                        "Purged " +
                          res.retention.purged.length +
                          " expired source(s) older than " +
                          res.retention.cutoff,
                      );
                      refresh();
                    } catch (e) {
                      setRetentionNote(
                        e instanceof Error
                          ? e.message
                          : "Retention purge failed",
                      );
                    } finally {
                      setRetentionBusy(false);
                    }
                  }}
                >
                  Purge expired sources
                </button>
              )}
            </div>
            {retentionNote && <p role="status">{retentionNote}</p>}
          </Panel>
        )}
      </div>
      <Panel title="Integrations">
        <Extensions />
      </Panel>
    </div>
  );
}
export function Profile({ member }: { member: Member }) {
  return <LiveCapacityProfile member={member} />;
}
export function Invite() {
  const { send } = useApp(),
    [email, set] = useState(""),
    [role, choose] = useState<Role>("Developer");
  return (
    <form
      onSubmit={(e) => {
        e.preventDefault();
        send({ type: "invitations", email, role });
      }}
    >
      <Field label="Email" type="email" required value={email} set={set} />
      <Field
        label="Role"
        value={role}
        options={[...roles]}
        set={(v) => choose(v as Role)}
      />
      <Save>{"Create invitation"}</Save>
    </form>
  );
}

function LiveCapacityProfile({ member }: { member: Member }) {
  const { p, send, busy } = useApp();
  const [m, set] = useState(member);
  const own = member.id === p.me,
    owner = current(p).role === "Owner";
  return (
    <>
      <h3>{member.name}</h3>
      {own && member.role !== "Observer" && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send({
              type: "capacityDeclare",
              revision: member.revision,
              skills: m.consent ? m.skills : "",
              hours: m.consent ? m.hours : 0,
              reserved: m.consent ? m.reserved : 0,
              starts: m.consent ? m.from : "",
              ends: m.consent ? m.to : "",
              consent: m.consent,
            });
          }}
        >
          <p>
            Declare your own skills and available capacity. Each update needs
            fresh owner review.
          </p>
          <label>
            <input
              type="checkbox"
              checked={m.consent}
              onChange={(e) => set({ ...m, consent: e.target.checked })}
            />{" "}
            Share my capacity with this project
          </label>
          {m.consent && (
            <>
              <Field
                label="Declared skills (comma separated)"
                value={m.skills}
                set={(skills) => set({ ...m, skills })}
              />
              <div className="pair">
                {(["from", "to", "hours", "reserved"] as const).map((k, i) => (
                  <Field
                    key={k}
                    label={["From", "To", "Total hours", "Reserved hours"][i]}
                    value={m[k]}
                    type={i < 2 ? "date" : "number"}
                    required
                    set={(v) => set({ ...m, [k]: i < 2 ? v : Number(v) })}
                  />
                ))}
              </div>
            </>
          )}
          <Save
            disabled={
              m.consent &&
              (!m.from || !m.to || m.from > m.to || m.reserved > m.hours)
            }
          >
            {m.consent ? "Save declaration" : "Withdraw capacity consent"}
          </Save>
        </form>
      )}
      {owner &&
        member.active &&
        member.consent &&
        member.role !== "Observer" && (
          <section className="subcard">
            <h3>Review declared capacity</h3>
            <p>
              {member.skills || "No skills declared"} · {member.hours} hours,{" "}
              {member.reserved} reserved · {member.from} to {member.to}
            </p>
            <p>
              {member.verified ? "Reviewed" : "Unreviewed"} · revision{" "}
              {member.revision}
            </p>
            <button
              disabled={busy}
              onClick={() =>
                send({
                  type: "profileReview",
                  id: member.id,
                  revision: member.revision,
                  approve: !member.verified,
                })
              }
            >
              {member.verified ? "Withdraw verification" : "Verify declaration"}
            </button>
          </section>
        )}
      {owner && !own && (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            send({
              type: "members",
              member: { ...member, role: m.role, active: m.active },
            });
          }}
        >
          <h3>Membership</h3>
          <Field
            label="Role"
            value={m.role}
            options={roles.filter((r) => r !== "Owner")}
            set={(role) => set({ ...m, role: role as Role })}
          />
          <label>
            <input
              type="checkbox"
              checked={m.active}
              onChange={(e) => set({ ...m, active: e.target.checked })}
            />{" "}
            Active membership
          </label>
          <Save>Save membership</Save>
        </form>
      )}
      {p.profiles
        .filter((x) => x.id === member.id)
        .map((x) => (
          <details key={x.revision}>
            <summary>
              Capacity revision {x.revision} ·{" "}
              {x.verified ? "Reviewed" : "Unreviewed"}
            </summary>
            <p>
              {x.consent
                ? x.skills +
                  " · " +
                  x.hours +
                  " hours · " +
                  x.from +
                  " to " +
                  x.to
                : "Consent withdrawn"}
            </p>
          </details>
        ))}
    </>
  );
}
