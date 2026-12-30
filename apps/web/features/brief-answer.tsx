import { useRef, useState } from "react";
import { useApp } from "../components/ui";
import { current } from "../services/domain";
import type { Hit, Answer, Preview } from "../services/brief";

type Turn = { question: string; result: Answer };

export function BriefAnswer({
  hits,
  query,
  open,
  draft,
}: {
  hits: Hit[];
  query: string;
  open: (h: Hit) => void;
  draft?: (text: string, quote: string) => void;
}) {
  const { service, p } = useApp();
  const [turns, setTurns] = useState<Turn[]>([]);
  const [follow, setFollow] = useState("");
  const [preview, setPreview] = useState<Preview>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const pending = useRef(false);
  if (current(p).role !== "Owner" || p.policy.paused || !service.answer)
    return null;
  const question = turns.length ? follow.trim() : query;
  async function ask(approved?: Preview) {
    if (!service.answer || pending.current || !question) return;
    pending.current = true;
    setError("");
    setBusy(true);
    try {
      const response = await service.answer(p.id, {
        query: question,
        previous: turns.at(-1)?.question ?? "",
        expected_version: p.version,
        records: hits
          .slice(0, 4)
          .map(({ kind, label, key, claim }) => ({ kind, label, key, claim })),
        ...(approved ? { preview: approved.preview, consent: true } : {}),
      });
      if ("preview" in response) setPreview(response);
      else {
        setPreview(undefined);
        if (response.status !== "complete")
          setError("Sarvam did not complete this request · " + response.reason);
        else {
          setTurns((old) => [...old, { question, result: response }]);
          setFollow("");
        }
      }
    } catch (e) {
      setPreview(undefined);
      setError(
        e instanceof Error ? e.message : "Check Agent runs before retrying.",
      );
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }
  return (
    <section className="panel brief-conversation">
      <h2>Ask Sarvam</h2>
      {turns.map(({ question, result }) => (
        <div key={result.run_id} className="brief-turn">
          <strong>{question}</strong>
          {!result.answers.length && (
            <p>No supported answer in these records.</p>
          )}
          {result.answers.map(({ text, ref, quote }, i) => (
            <div key={i}>
              <p>{text}</p>
              <button
                className="brief-proof"
                onClick={() => open(hits[Number(ref.slice(1)) - 1])}
              >
                <small>{ref} · Open evidence</small>“{quote}”
              </button>
              {draft && <button onClick={() => draft(text,quote)}>Use in draft requirement</button>}
            </div>
          ))}
        </div>
      ))}
      {turns.length > 0 && (
        <input
          aria-label="Follow-up question"
          disabled={busy}
          placeholder="Ask about the same evidence…"
          maxLength={240}
          value={follow}
          onChange={(e) => {
            setFollow(e.target.value);
            setPreview(undefined);
          }}
        />
      )}
      {preview ? (
        <>
          <p>Review what Sarvam will receive · up to {preview.tokens} tokens</p>
          {preview.excerpt.previous_question && (
            <p>Previous question · {preview.excerpt.previous_question}</p>
          )}
          <strong>{preview.excerpt.question}</strong>
          {Object.entries(preview.excerpt.records).map(([ref, text]) => (
            <p key={ref}>
              {ref} · {text}
            </p>
          ))}
          <button
            className="primary"
            disabled={busy}
            onClick={() => ask(preview)}
          >
            Approve and send once
          </button>{" "}
          <button disabled={busy} onClick={() => setPreview(undefined)}>
            Cancel
          </button>
        </>
      ) : (
        <>
          <p>
            Preview the question and up to four records for free. Sending uses
            your project budget. Check each answer against its quote.
          </p>
          {p.policy.sarvamApproved && p.policy.monthly_inr > 0 ? (
            <button disabled={busy || !question} onClick={() => ask()}>
              Preview question
            </button>
          ) : (
            <p>Enable Sarvam and set a budget in Settings.</p>
          )}
        </>
      )}
      {busy && (
        <p role="status">
          {preview ? "Waiting for Sarvam…" : "Preparing preview…"}
        </p>
      )}
      {error && <p role="alert">{error}</p>}
    </section>
  );
}
