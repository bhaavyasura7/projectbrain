import { useState } from "react";
import { Field, Row, person, useApp, Panel, pretty } from "../components/ui";
import type { Artifact } from "../services/contracts";
import { day, latest, ref, refSource } from "../services/domain";
import { segments, speakerId } from "../services/transcript";
export function SegmentEditor({
  text,
  set,
  open = false,
}: {
  text: string;
  set: (s: string) => void;
  open?: boolean;
}) {
  const { p } = useApp(),
    parts = segments(text),
    [line, select] = useState(0);
  const x = parts[line] || parts[0];
  if (!x) return null;
  const update = (newFields: Partial<typeof x>) => {
    const a = { ...x, ...newFields };
    const rows = text.split(/\r?\n/);
    rows[x.line - 1] = [
      a.start + (a.end && a.start ? " – " + a.end : ""),
      (a.speaker || "Unknown") + ":",
      a.body,
    ]
      .filter(Boolean)
      .join(" ");
    set(rows.join("\n"));
  };
  return (
    <details open={open}>
      <summary>
        Review {parts.length} segments ·{" "}
        {parts.filter((x) => !speakerId(p, x.speaker)).length} unknown speakers
      </summary>
      <Field
        label="Original line"
        options={parts.map((s, i) => [
          String(i),
          s.line + " · " + s.quote.slice(0, 52),
        ])}
        value={String(parts.indexOf(x))}
        set={(v) => select(+v)}
      />
      <Field
        label={"Map speaker · " + (x.speaker || "unknown")}
        value={speakerId(p, x.speaker)}
        options={[
          ["", "Unknown"],
          ...p.members
            .filter((m) => m.active)
            .map((m) => [m.id, m.name] as [string, string]),
        ]}
        set={(v) => update({ speaker: v ? person(p, v) : "Unknown" })}
      />
      <div className="pair">
        <Field
          label="Start · blank if unknown"
          value={x.start.slice(0, 5)}
          type="time"
          set={(v) => update({ start: v })}
        />
        <Field
          label="End · blank if unknown"
          type="time"
          value={x.end.slice(0, 5)}
          set={(v) => update({ end: v })}
        />
      </div>
      <p>{x.body}</p>
      <small>Edits are saved only when you submit this version.</small>
    </details>
  );
}
export function Details({
  a,
  set,
  locked = false,
}: {
  locked?: boolean;
  a: Artifact;
  set: (a: Artifact) => void;
}) {
  const { p } = useApp();
  return (
    <>
      {a.kind === "ADR" && (
        <Field
          label="Alternatives and rejection reasons"
          type="area"
          value={a.alternatives || ""}
          set={(alternatives) => set({ ...a, alternatives })}
        />
      )}
      {["Milestone", "Commitment"].includes(a.kind) && (
        <Field
          label="Target date"
          type="date"
          value={a.due || ""}
          set={(due) => set({ ...a, due })}
          required
        />
      )}
      {a.kind === "Commitment" && (
        <>
          <Field
            label="Commitment owner"
            options={[
              ["", "Select member"],
              ...p.members
                .filter((m) => m.active && m.role !== "Observer")
                .map((m) => [m.id, m.name] as [string, string]),
            ]}
            value={a.owner || ""}
            set={(owner) => set({ ...a, owner })}
            required
          />
          <Field
            label="Condition"
            value={a.condition || ""}
            set={(condition) => set({ ...a, condition })}
          />
          <label>
            <input
              type="checkbox"
              checked={!!a.resolved}
              onChange={(e) => set({ ...a, resolved: e.target.checked })}
            />
            Fulfilled
          </label>
        </>
      )}
      {a.kind === "Claim" && (
        <Field
          label="Supersede a conflicting claim on approval"
          value={a.supersedes || ""}
          options={[
            ["", "Keep separate"],
            ...latest(p.artifacts, true)
              .filter((x) => x.kind === "Claim" && x.id !== a.id)
              .map(
                (x) =>
                  [ref(x), x.title + " · " + x.body.slice(0, 40)] as [
                    string,
                    string,
                  ],
              ),
          ]}
          set={(supersedes) => set({ ...a, supersedes })}
        />
      )}
      {!locked && p.sources.length > 0 && (
        <Field
          label="Cite an existing source"
          value={
            p.sources.some((s) => refSource(s) === a.source) ? a.source : ""
          }
          set={(source) => set({ ...a, source })}
          options={[
            ["", "Custom reference"],
            ...p.sources.map(
              (s) =>
                [refSource(s), refSource(s) + " · " + s.text.slice(0, 46)] as [
                  string,
                  string,
                ],
            ),
          ]}
        />
      )}
    </>
  );
}
export function VersionDiff({
  versions,
  draft,
}: {
  versions: Artifact[];
  draft: Artifact;
}) {
  const [base, choose] = useState(versions.length - 2);
  const prior = versions[base] || versions.at(-1);
  if (!prior) return null;
  const old = prior.body.split("\n"),
    next = draft.body.split("\n");
  return (
    <details>
      <summary>Compare revisions</summary>
      <Field
        label="Compare against"
        options={versions.map((a, i) => [String(i), ref(a)])}
        value={String(versions.indexOf(prior))}
        set={(x) => choose(+x)}
      />
      <div className="pair">
        <blockquote>
          {prior.title}
          <br />
          {prior.source}
        </blockquote>
        <blockquote>
          {draft.title}
          <br />
          {draft.source}
        </blockquote>
      </div>
      {old
        .filter((x) => !next.includes(x))
        .map((x, i) => (
          <p className="danger" key={i}>
            − {x}
          </p>
        ))}
      {next
        .filter((x) => !old.includes(x))
        .map((x, i) => (
          <p className="added" key={i}>
            + {x}
          </p>
        ))}
      {prior.body === draft.body && <p>No changes to the body.</p>}
    </details>
  );
}
export function DueRecords() {
  const { p, show, go } = useApp();
  const list = latest(p.artifacts, true)
    .filter((a) => a.due && !a.resolved)
    .sort((a, b) => a.due!.localeCompare(b.due!));
  const reviewed = p.commitments || [];
  if (!list.length && !reviewed.length) return null;
  return (
    <Panel title="Commitments and milestones">
      {reviewed.map((c) => (
        <Row
          key={c.id}
          title={c.quote}
          sub={[
            c.source,
            c.ownerName,
            c.due,
            c.status,
            c.condition && "Condition: " + c.condition,
          ]
            .filter(Boolean)
            .join(" · ")}
          on={() => go("Approvals")}
        />
      ))}
      {list.map((a) => (
        <Row
          key={a.id}
          title={a.title}
          sub={[
            a.kind,
            a.owner && person(p, a.owner),
            a.condition,
            pretty(a.due!),
            a.due! < day(p.zone) && "Overdue",
          ]
            .filter(Boolean)
            .join(" · ")}
          on={() => show({ name: a.kind, a })}
        />
      ))}
    </Panel>
  );
}
