import { LocalDictation } from "./local-dictation";
import { StandupAnalysis } from "./standup-analysis";
import { CaptionReceiver } from "./caption-receiver";
import { SegmentEditor, DueRecords } from "./verification";
import { parseCaptions, segments } from "../services/transcript";
import { useState } from "react";
import {
  useApp,
  Panel,
  Field,
  Row,
  Empty,
  Tabs,
  Stepper,
  type StepItem,
  stamp,
} from "../components/ui";
import {
  day,
  now,
  uid,
  refSource,
  latest,
  current,
  lead,
  ref,
} from "../services/domain";
import type { Source, MemoryClaim } from "../services/contracts";

export function Standups() {
  const { p, show, go } = useApp();
  return (
    <>
      <div className="row">
        <button
          className="primary"
          onClick={() => show({ name: "New standup" })}
        >
          New standup
        </button>
        <button onClick={() => show({ name: "Check-in" })}>
          Structured check-in
        </button>
        <button onClick={() => go("Approvals")}>Review proposals</button>
      </div>

      <DueRecords />
      <div className="columns">
        <Panel title="Source history">
          {[...p.sources].reverse().map((s) => (
            <Row
              key={refSource(s)}
              title={s.text.slice(0, 75)}
              sub={refSource(s) + " · " + s.date}
              on={() => show({ name: "Review source", s })}
            />
          ))}
          {!p.sources.length && <Empty />}
        </Panel>
        <Panel title="Standup agenda">
          {p.agenda.map((entry, index) => (
            <p key={index}>
              {entry.title} · {entry.detail}
            </p>
          ))}
          {!p.agenda.length && (
            <p>No tasks or commitments need discussion today.</p>
          )}
        </Panel>
      </div>
    </>
  );
}
export function Capture({ source, mode }: { source?: Source; mode: string }) {
  const { p, send, openSourceReview } = useApp(),
    check = mode === "Check-in",
    [step, setStep] = useState(0),
    [text, set] = useState(source?.text || ""),
    [received, markReceived] = useState(false),
    [reading, setReading] = useState(false),
    [date, change] = useState(source?.date || day(p.zone)),
    [consent, allow] = useState(false),
    [queue, setQueue] = useState(false),
    [draftId] = useState(() => "SU-" + uid().slice(0, 8)),
    [draftAt] = useState(now),
    [error, msg] = useState(""),
    [answers, update] = useState(["", "", "", ""]);
  const old =
    source &&
    p.sources.some((x) => x.id === source.id && x.revision > source.revision);
  const extracted = source && p.extractions?.some(
    (batch) => !batch.stale && batch.source === refSource(source),
  );
  const labels = ["Done", "Planned", "Blocked", "Commitment"];
  const body = check
    ? answers
        .map((s, i) =>
          s.trim()
            ? current(p).name.split(" ")[0] + ": " + labels[i] + " " + s
            : "",
        )
        .filter(Boolean)
        .join("\n")
    : text;
  const parsed = check ? [] : segments(text);
  const canQueue = lead(p) && !p.policy.paused;
  const queueExtraction = canQueue && queue;
  const extractionChoice =
    lead(p) &&
    (p.policy.paused ? (
      <p>Automation is paused. You can still save and queue analysis later.</p>
    ) : (
      <label className="check-item">
        <input
          type="checkbox"
          checked={queue}
          onChange={(e) => setQueue(e.target.checked)}
        />
        <span>
          Queue local extraction after saving. Review suggestions in Approvals
          before changing tasks.
        </span>
      </label>
    ));
  const save = (content: string, approved: boolean, extract: boolean, origin?: "caption") =>
    send(
      {
        type: check ? "checkins" : (source?.kind ?? "meetings"),
        ...(extract ? { queueExtraction: true } : {}),
        source: {
          id: source?.id || draftId,
          text: content,
          date,
          consent: approved,
          revision: source?.revision || 0,
          author: p.me,
          at: draftAt,
        },
      },
      extract ? "Approvals" : "Standups",
      origin,
    );
  const steps: StepItem[] = check
    ? [
        {
          label: "Check-in updates",
          caption: "4 quick prompts",
          valid: !!date && !!body.trim(),
          error: "Choose a date and enter at least one update.",
          content: (
            <div className="step-card">
              <Field
                label={"Meeting date · " + p.zone}
                type="date"
                required
                value={date}
                set={change}
              />
              <div className="pair">
                {labels.map((s, i) => (
                  <Field
                    key={s}
                    label={s}
                    value={answers[i]}
                    set={(v) =>
                      update(answers.map((x, j) => (i === j ? v : x)))
                    }
                  />
                ))}
              </div>
            </div>
          ),
        },
        {
          label: "Review & consent",
          caption: "Confirm before save",
          valid: consent && !!body.trim(),
          error: "Confirm participant consent before saving.",
          content: (
            <div className="step-card">
              <div className="step-summary">
                <div>
                  <small>Date</small>
                  <strong>{date}</strong>
                </div>
                <div>
                  <small>Lines recorded</small>
                  <strong>{body.split("\n").filter(Boolean).length}</strong>
                </div>
              </div>
              <blockquote>{body || "No updates entered yet."}</blockquote>
              <label className="check-item">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => allow(e.target.checked)}
                />
                <span>I confirm participant consent for this source.</span>
              </label>
              {extractionChoice}
            </div>
          ),
        },
      ]
    : [
        {
          label: source ? "Correct text" : "Transcript",
          caption: "Date & input",
          valid: !!date && !!text.trim(),
          error: "Select a meeting date and enter or upload a transcript.",
          content: (
            <div className="step-card">
              <Field
                label={"Meeting date · " + p.zone}
                type="date"
                required
                value={date}
                set={change}
              />
              <p>
                Paste text, upload a transcript or receive captions from a
                meeting. Use one statement per line, Include a timestamp,
                speaker and task ID. Missing speaker or time is unknown.
              </p>
              {!source && !text && !reading && (
                <LocalDictation
                  receive={(draft) => {
                    msg("");
                    allow(false);
                    set(draft);
                  }}
                />
              )}
              {!source && !text && !reading && (
                <CaptionReceiver
                  key={JSON.stringify([p.id, p.me, date, canQueue])}
                  project={p.name}
                  canQueue={canQueue && !!date}
                  receive={async (draft, automatic) => {
                    msg("");
                    allow(false);
                    markReceived(true);
                    set(draft);
                    if (automatic && canQueue && date) {
                      allow(true);
                      setQueue(true);
                      const saved = await save(draft, true, true, "caption");
                      if (!saved) {
                        msg(
                          "Save unconfirmed. Keep this draft and check Source history before retrying.",
                        );
                      }
                      return saved;
                    }
                  }}
                />
              )}
              {received && text && (
                <p role="status">
                  Meeting draft received. Times are elapsed from capture start.
                  Check the date, speakers and text before saving.
                </p>
              )}
              <label>
                Transcript file
                <input
                  type="file"
                  accept=".txt,.vtt,.srt,.md"
                  disabled={reading}
                  onChange={async (e) => {
                    const f = e.target.files?.[0];
                    if (!f) return;
                    if (f.size > 100000) {
                      msg("File exceeds 100 KB");
                      return;
                    }
                    msg("");
                    setReading(true);
                    try {
                      const fileText = parseCaptions(await f.text());
                      markReceived(false);
                      set((previous) =>
                        previous === text ? fileText : previous,
                      );
                    } catch {
                      msg("Unable to read this file. Try a text transcript.");
                    } finally {
                      setReading(false);
                    }
                  }}
                />
              </label>
              {error && <p className="warning">{error}</p>}
              <Field
                label={source ? "Corrected transcript" : "Transcript"}
                type="area"
                required
                value={text}
                set={(value) => {
                  if (!value) markReceived(false);
                  set(value);
                }}
              />
            </div>
          ),
        },
        {
          label: "Speakers & times",
          caption: parsed.length + " segments",
          content: (
            <div className="step-card">
              <SegmentEditor open text={text} set={set} />
              {!parsed.length && (
                <p>No speaker segments detected yet. Return to add text.</p>
              )}
            </div>
          ),
        },
        {
          label: "Consent & save",
          caption: "Confirm source",
          valid: consent && !!body.trim(),
          error: "Confirm participant consent before saving.",
          content: (
            <div className="step-card">
              <div className="step-summary">
                <div>
                  <small>Meeting date</small>
                  <strong>{date}</strong>
                </div>
                <div>
                  <small>Segments</small>
                  <strong>{parsed.length}</strong>
                </div>
              </div>
              <blockquote>{text}</blockquote>
              <label className="check-item">
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => allow(e.target.checked)}
                />
                <span>I confirm participant consent for this source.</span>
              </label>
              {extractionChoice}
            </div>
          ),
        },
      ];
  return (
    <>
      {source && (
        <div className="step-card">
          <div className="dialog-meta">
            <div className="row">
              <span className="badge c0">{refSource(source)}</span>
              <span>
                {stamp(source.at)} · {source.date}
              </span>
            </div>
          </div>
          <blockquote>{source.text}</blockquote>
          {!old && current(p).role === "Owner" && (
            <StandupAnalysis
              key={refSource(source) + "-" + p.version}
              source={source}
            />
          )}
          <div className="row">
            {!old && lead(p) && (
              <button
                type="button"
                className="primary"
                disabled={!extracted && p.policy.paused}
                onClick={() => extracted
                  ? openSourceReview(refSource(source))
                  : send({ type: "extract", id: refSource(source) }, "Approvals")
                }
              >
                {extracted ? "Review extraction" : "Queue local extraction"}
              </button>
            )}

            {!old && lead(p) && <ClaimDraft source={source} />}
            {current(p).role === "Owner" && (
              <button
                type="button"
                className="danger"
                onClick={() =>
                  confirm(
                    "Permanently remove this source, its versions, extracted candidates, claims and linked proposals? Already-applied task changes are retained.",
                  ) && send({ type: "purge", id: source.id })
                }
              >
                Purge source
              </button>
            )}
          </div>
          {
            <small>
              Local extraction stays on this server. Open Approvals to review
              queued results.
            </small>
          }
        </div>
      )}
      {!old && (
        <Stepper
          steps={steps}
          step={step}
          setStep={setStep}
          onSubmit={() => save(body, consent, queueExtraction)}
          submitDisabled={!consent || !body.trim()}
          submitLabel={
            queueExtraction
              ? "Save & queue extraction"
              : source
                ? "Save new version"
                : "Save & review in Standups"
          }
        />
      )}
    </>
  );
}
export function Memory() {
  const { p, show } = useApp(),
    [query, set] = useState(""),
    [tab, choose] = useState("Search"),
    [date, change] = useState(""),
    [filter, limit] = useState("");
  const match = (s: string) => s.toLowerCase().includes(query.toLowerCase()),
    within = (s: string) => !date || s.slice(0, 10) <= date;
  const all = p.artifacts.filter((a) => within(a.at)),
    approved = latest(all, true).filter(
      (a) => !all.some((b) => b.approved && b.supersedes === ref(a)),
    );
  const hits = [
    ...(p.memoryClaims || [])
      .filter((c) => within(c.at))
      .map((c) => ({
        title: c.subject,
        text: c.value + " · " + c.quote,
        sub: c.source + " · " + c.status,
        on: undefined,
      })),
    ...(!date
      ? [...p.tasks, ...p.history].map((t) => ({
          title: t.id + " · " + t.title,
          text: t.criteria + " · " + t.status,
          sub:
            "r" +
            t.revision +
            " · " +
            (p.tasks.includes(t) ? "Task" : "Historical"),
          on: p.tasks.includes(t)
            ? () => show({ name: "Task details", t })
            : undefined,
        }))
      : []),
    ...all.map((a) => ({
      title: a.title,
      text: a.body + " · " + a.source,
      sub:
        ref(a) +
        " · " +
        (!a.approved
          ? "Proposed"
          : !approved.includes(a)
            ? "Historical"
            : a.kind === "Claim" &&
                approved.some(
                  (b) =>
                    b.kind === "Claim" &&
                    a.title === b.title &&
                    a.body !== b.body,
                )
              ? "Contested"
              : "Current"),
      on: () => show({ name: a.kind, a }),
    })),
    ...p.sources
      .filter((s) => within(s.at))
      .map((s) => ({
        title: refSource(s),
        text: s.text,
        sub:
          s.date +
          " · " +
          (p.sources.some(
            (x) => x.id === s.id && x.revision > s.revision && within(x.at),
          )
            ? "Historical"
            : "Source"),
        on: () => show({ name: "Review source", s }),
      })),
    ...p.events
      .filter((e) => within(e.at))
      .map((e) => ({
        title: e.task + " · " + e.kind,
        text: e.detail,
        sub:
          e.outcome +
          " · " +
          e.scope +
          " · r" +
          e.revision +
          (p.tasks.find((t) => t.id === e.task)?.revision !== e.revision
            ? " · Stale"
            : ""),
        on: undefined,
      })),
  ].filter(
    (x) =>
      (!filter || x.sub.endsWith(" · " + filter)) &&
      match(x.title + x.text + x.sub),
  );
  return (
    <>
      <Tabs
        options={["Search", "Claims & commitments", "Evidence"]}
        value={tab}
        set={choose}
      />
      {tab === "Search" ? (
        <Panel title="Project memory">
          <div className="pair">
            <Field label="Search facts and sources" value={query} set={set} />
            <Field label="As of · UTC" value={date} set={change} type="date" />
          </div>
          <Field
            label="Result type"
            options={[
              ["", "All results"],
              "Task",
              "Historical",
              "Current",
              "Contested",
              "Proposed",
              "Source",
              "Stale",
            ]}
            value={filter}
            set={limit}
          />
          {date && (
            <small>Task snapshots without timestamps are excluded.</small>
          )}
          {date && <LiveMemorySearch query={query} date={date} />}
          {hits.map((x, i) => (
            <Row
              key={i}
              title={x.title}
              sub={x.sub + " · " + x.text}
              on={x.on}
            />
          ))}
          {!hits.length && <Empty text="Unknown · no matching evidence" />}
        </Panel>
      ) : tab === "Evidence" ? (
        <div className="columns">
          <Panel title="Evidence history">
            {p.events.map((e) => (
              <Row
                key={e.id}
                title={[e.origin, e.kind, e.outcome]
                  .filter(Boolean)
                  .join(" · ")}
                sub={
                  e.task +
                  " r" +
                  e.revision +
                  " · " +
                  e.detail +
                  " · " +
                  stamp(e.at)
                }
              />
            ))}
            {!p.events.length && <Empty />}
          </Panel>
        </div>
      ) : (
        <LiveClaims />
      )}
    </>
  );
}

function ClaimDraft({ source }: { source: Source }) {
  const { send, busy } = useApp();
  const [subject, setSubject] = useState(""),
    [value, setValue] = useState(""),
    [line, setLine] = useState("");
  const lines = source.text.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/);
  return (
    <details>
      <summary>Draft a memory claim</summary>
      <Field label="Subject" value={subject} set={setSubject} />
      <Field label="Reported value" value={value} set={setValue} type="area" />
      <Field
        label="Exact source line"
        value={line}
        set={setLine}
        options={[
          ["", "Select evidence"],
          ...lines.flatMap((text, i) =>
            text.trim()
              ? [[String(i + 1), i + 1 + " · " + text] as [string, string]]
              : [],
          ),
        ]}
      />
      <button
        disabled={busy || !subject.trim() || !value.trim() || !line}
        onClick={() =>
          send(
            {
              type: "memoryClaim",
              source: refSource(source),
              line: Number(line),
              subject,
              value,
            },
            "Memory & evidence",
          )
        }
      >
        Save claim for review
      </button>
    </details>
  );
}
function ClaimCard({ claim }: { claim: MemoryClaim }) {
  const { p, send, busy } = useApp();
  const [note, setNote] = useState(""),
    [supersedes, setSupersedes] = useState("");
  const alternatives = (p.memoryClaims || []).filter(
    (c) =>
      c.id !== claim.id &&
      c.subject.trim().toLowerCase() === claim.subject.trim().toLowerCase() &&
      ["Current", "Contested"].includes(c.status),
  );
  return (
    <section className="subcard">
      <strong>
        {claim.subject} · {claim.status}
      </strong>
      <p>{claim.value}</p>
      <blockquote>{claim.quote}</blockquote>
      <small>
        {claim.source} · line {claim.line} · span {claim.start}–{claim.end}
      </small>
      {claim.rationale && <p>{claim.rationale}</p>}
      {claim.status === "Proposed" && lead(p) && (
        <>
          <Field
            label="Review rationale"
            value={note}
            set={setNote}
            type="area"
          />
          <Field
            label="Supersede an existing assertion (optional)"
            value={supersedes}
            set={setSupersedes}
            options={[
              ["", "Keep both assertions"],
              ...alternatives.map((c) => [c.id, c.value] as [string, string]),
            ]}
          />
          <div className="row">
            <button
              disabled={busy || !note.trim()}
              onClick={() =>
                send({
                  type: "memoryReview",
                  id: claim.id,
                  action: "approve",
                  note,
                  ...(supersedes ? { supersedes } : {}),
                })
              }
            >
              Approve claim
            </button>
            <button
              disabled={busy || !note.trim()}
              onClick={() =>
                send({
                  type: "memoryReview",
                  id: claim.id,
                  action: "reject",
                  note,
                })
              }
            >
              Reject claim
            </button>
          </div>
        </>
      )}
    </section>
  );
}
function LiveClaims() {
  const { p } = useApp();
  return (
    <>
      <Panel title="Reviewed claims">
        {(p.memoryClaims || []).map((c) => (
          <ClaimCard key={c.id} claim={c} />
        ))}
        {!p.memoryClaims?.length && (
          <Empty text="No claims. Open a current standup source to draft one." />
        )}
      </Panel>
      <DueRecords />
    </>
  );
}
function LiveMemorySearch({ query, date }: { query: string; date: string }) {
  const { service, p } = useApp();
  const [result, setResult] = useState<{ key: string; items: MemoryClaim[] }>(),
    [error, setError] = useState("");
  const key = JSON.stringify([p.id, p.version, query, date]);
  return (
    <div>
      <button
        onClick={async () => {
          setError("");
          try {
            const response = await service.memorySearch?.(p.id, query, date);
            if (response) setResult({ key, items: response.claims });
          } catch {
            setError("Memory search unavailable");
          }
        }}
      >
        Search historical claims
      </button>
      {error && <p role="alert">{error}</p>}
      {result?.key === key &&
        (result.items.length ? (
          result.items.map((c) => (
            <Row
              key={c.id}
              title={c.subject + " · " + c.status}
              sub={c.value + " · " + c.source + " · " + c.quote}
            />
          ))
        ) : (
          <Empty text="Unknown · no matching claims" />
        ))}
    </div>
  );
}
