import { useRef, useState } from "react";
import type {
  AnalysisItem,
  AnalysisResult,
  Source,
} from "../services/contracts";
import { sourceLines } from "../services/blockers";
import { blank, refSource } from "../services/domain";
import { useApp } from "../components/ui";

export function StandupAnalysis({ source }: { source: Source }) {
  const { p, service, busy, review, rememberReview } = useApp();
  const saved = review?.source === refSource(source) ? review : undefined;
  const lines = sourceLines(source);
  const count = lines.length;
  const flagged = new Set(
    p.extractions?.find((batch) => !batch.stale && batch.source === refSource(source))
      ?.candidates.filter((c) => c.status === "Needs clarification" &&
        c.line > 0 && lines[c.line - 1]?.includes(c.quote)).map((c) => c.line),
  );
  const [start, first] = useState(saved?.start ?? 1);
  const [end, last] = useState(saved?.end ?? Math.min(count, 5));
  const [result, set] = useState<AnalysisResult | undefined>(saved?.response);
  const [consent, allow] = useState(false);
  const [error, report] = useState("");
  const [pending, wait] = useState(false);
  const lock = useRef(false);
  if (!service.analyze || !source.consent) return null;
  const preview = result && "preview" in result ? result : undefined;
  const enabled =
    p.policy.sarvamApproved && !p.policy.paused && p.policy.monthly_inr > 0;
  const valid = Number.isInteger(start) && Number.isInteger(end) && start >= 1 && start <= end && end <= count && end - start < 8;
  const fits = preview && preview.tokens <= p.policy.runTokens;
  function reset() {
    allow(false);
    set(undefined);
    report("");
  }
  function selectRange(from: number, to: number) {
    reset();
    first(from);
    last(to);
  }
  async function run(send: boolean) {
    if (
      !service.analyze ||
      lock.current ||
      !valid ||
      busy ||
      (send && (!enabled || !consent || !fits))
    )
      return;
    lock.current = true;
    wait(true);
    reset();
    try {
      const response = await service.analyze(p.id, refSource(source), {
        start,
        end,
        expected_version: p.version,
        ...(send && preview ? { preview: preview.preview, consent: true } : {}),
      });
      if ("items" in response && response.status === "complete") {
        rememberReview?.({
          project: p.id,
          actor: p.me,
          source: refSource(source),
          start,
          end,
          response,
        });
      }
      set(response);
    } catch (e) {
      report(
        (e as Error).message +
          (send ? " Check Agent runs before retrying." : ""),
      );
    } finally {
      lock.current = false;
      wait(false);
    }
  }
  return (
    <details className="subcard">
      <summary>
        Analyze standup with Sarvam{saved ? " · Review suggestions" : ""}
      </summary>
      {saved && (
        <div className="row">
          <button
            type="button"
            disabled={pending}
            onClick={() => {
              reset();
              first(saved.start);
              last(saved.end);
              set(saved.response);
            }}
          >
            Last analysis · lines {saved.start}–{saved.end}
          </button>
          <button
            type="button"
            disabled={pending}
            onClick={() => {
              rememberReview?.();
              reset();
            }}
          >
            Clear suggestions
          </button>
        </div>
      )}
      <p>
        {count === 1
          ? "This standup has one line."
          : "Select up to eight lines from this standup (" +
            count +
            " lines total)."}{" "}
        Previewing stays local. Check the text for private details.
      </p>
      {flagged.size > 0 && (
        <label>
          Lines needing clarification
          <select
            value={start === end && flagged.has(start) ? start : ""}
            disabled={pending}
            onChange={(e) => {
              const line = Number(e.target.value);
              if (flagged.has(line)) selectRange(line, line);
            }}
          >
            <option value="" disabled>Choose a line to inspect</option>
            {[...flagged].sort((a, b) => a - b).map((line) => (
              <option key={line} value={line}>Line {line}</option>
            ))}
          </select>
        </label>
      )}
      <div className="pair">
        <label>
          First line
          <input
            type="number"
            min={1}
            max={count}
            value={start}
            disabled={pending}
            onChange={(e) => {
              reset();
              first(Number(e.target.value));
            }}
          />
        </label>
        <label>
          Last line
          <input
            type="number"
            min={start}
            max={Math.min(count, start + 7)}
            value={end}
            disabled={pending}
            onChange={(e) => {
              reset();
              last(Number(e.target.value));
            }}
          />
        </label>
      </div>
      {count > 8 && (
        <div className="row">
          <button type="button" disabled={pending || !valid || start === 1}
            onClick={() => selectRange(Math.max(1, start - 8), start - 1)}>
            Previous lines
          </button>
          <button type="button" disabled={pending || !valid || end === count}
            onClick={() => selectRange(end + 1, Math.min(count, end + 8))}>
            Next lines
          </button>
        </div>
      )}
      <button
        type="button"
        disabled={pending || busy || !valid}
        onClick={() => run(false)}
      >
        Preview selected lines
      </button>
      {pending && <p role="status">Processing selected lines…</p>}
      {error && <p role="alert">{error}</p>}
      {preview && (
        <>
          {preview.lines.map((x) => (
            <blockquote key={x.line}>
              {x.line} · {x.text}
            </blockquote>
          ))}
          <p>
            One request can reserve up to {preview.tokens} tokens. Project limit
            per run is {p.policy.runTokens}.
          </p>
          {!enabled ? (
            <p>
              Enable Sarvam in Settings with a positive budget and unpause
              automation.
            </p>
          ) : !fits ? (
            <p>Choose fewer lines or review the token limit in Settings.</p>
          ) : (
            <>
              <label>
                <input
                  type="checkbox"
                  checked={consent}
                  onChange={(e) => allow(e.target.checked)}
                />
                I have permission to send these lines to Sarvam for analysis and
                use project credits once.
              </label>
              <button
                type="button"
                className="primary"
                disabled={!consent || pending || busy}
                onClick={() => run(true)}
              >
                Analyze with Sarvam
              </button>
            </>
          )}
        </>
      )}
      {result && "items" in result && (
        <>
          {result.status !== "complete" ? (
            <p role="alert">
              {result.reason === "invalid"
                ? "The response did not pass validation. No suggestions were saved. Check usage before trying a shorter excerpt."
                : "Analysis unavailable · " +
                  result.reason +
                  ". Check Audit & runs."}
            </p>
          ) : (
            <p role="status">
              {result.items.length}{" "}
              {result.items.length === 1 ? "suggestion" : "suggestions"} ·{" "}
              {result.rejected} rejected{" "}
              {result.rejected === 1 ? "citation" : "citations"}. Review before
              saving. The latest analysis stays in this tab until you reload,
              switch projects or change the source.
            </p>
          )}
          {result.items.map((item) => (
            <Suggestion key={item.line} item={item} source={source} />
          ))}
        </>
      )}
    </details>
  );
}

function Suggestion({ item, source }: { item: AnalysisItem; source: Source }) {
  const { p, show, send, busy, review, rememberReview, openSourceReview } = useApp();
  const batch = p.extractions?.find(
    (b) => !b.stale && b.source === refSource(source),
  );
  const matched = batch?.candidates.some(
    (c) =>
      c.line === item.line &&
      c.quote === item.quote &&
      c.task === item.task &&
      !["Rejected", "Resolved"].includes(c.status),
  );
  const citation = refSource(source) + " · line " + item.line;
  const task = p.tasks.find((t) =>
    item.task ? t.id === item.task : t.labels === citation,
  );
  const recorded = p.memoryClaims?.some(
    (c) =>
      c.source === refSource(source) &&
      c.line === item.line &&
      c.subject === item.title,
  );
  const options =
    p.allocationOptions
      ?.find((o) => o.id === task?.id)
      ?.candidates.filter((c) => !c.reason) ?? [];
  return (
    <section className="subcard">
      <small>
        {item.kind} · {citation}
      </small>
      <h3>{item.title}</h3>
      <blockquote>{item.quote}</blockquote>
      {item.due && <p>Proposed due date · {item.due}</p>}
      {item.reasons.map((reason) => (
        <p key={reason}>{reason}</p>
      ))}
      <div className="row">
        {task &&
          item.task &&
          review?.source === refSource(source) &&
          (!batch || matched) && (
            <button
              type="button"
              disabled={busy || p.policy.paused}
              onClick={() => {
                rememberReview?.({ ...review, focusLine: item.line });
                if (batch) openSourceReview(refSource(source));
                else
                  void send(
                    { type: "extract", id: refSource(source) },
                    "Approvals",
                  );
              }}
            >
              {batch ? "Open standup plan" : "Queue local review in Approvals"}
            </button>
          )}
        {task ? (
          <button
            type="button"
            onClick={() => show({ name: "Task details", t: task })}
          >
            Review {task.id}
          </button>
        ) : (
          ["planned", "commitment", "blocker"].includes(item.kind) && (
            <button
              type="button"
              onClick={() =>
                show({
                  name: "Task details",
                  t: {
                    ...blank(p),
                    title: item.title,
                    date: item.due ?? "",
                    labels: citation,
                  },
                })
              }
            >
              Draft task
            </button>
          )
        )}
        {task &&
          !task.owner &&
          item.kind !== "clarification" &&
          item.kind !== "done" &&
          options.length > 0 && (
            <button
              type="button"
              onClick={() => show({ name: "Delegate", t: task })}
            >
              Review {options.length} eligible assignees
            </button>
          )}
        {recorded ? (
          <small>Already proposed for memory</small>
        ) : (
          item.kind !== "clarification" && (
            <button
              type="button"
              disabled={busy}
              onClick={() =>
                send(
                  {
                    type: "memoryClaim",
                    source: refSource(source),
                    line: item.line,
                    subject: item.title,
                    value: item.quote,
                  },
                  "Memory & evidence",
                )
              }
            >
              Propose for memory
            </button>
          )
        )}
      </div>
    </section>
  );
}
