import { useState } from "react";
import { Panel, Row, useApp, Empty } from "../components/ui";
import { current, day, shift } from "../services/domain";

export function Operations() {
  const { p, send, refresh, busy, go, modelCheck, service } = useApp(),
    owner = current(p).role === "Owner";
  const [reconcileNote, setReconcileNote] = useState("");
  const [reconciling, setReconciling] = useState(false);
  const cutoff = shift(day(p.zone), -p.policy.retention);
  const lastCheck = p.runs.find((run) => Boolean(run.model) && run.calls > 0);
  const jobs = p.jobs || [];
  const usage = p.usage;
  return (
    <Panel
      title="Usage and recovery"
      action={<button onClick={() => refresh()}>Refresh status</button>}
    >
      {usage ? (
        <>
          <Row
            title={
              "₹" +
              usage.spent +
              " of ₹" +
              p.policy.monthly_inr +
              " accounted this month (includes reserved usage)"
            }
            sub={
              usage.calls +
              " / " +
              p.policy.calls +
              " daily calls · " +
              usage.tokens +
              " / " +
              p.policy.tokens +
              " daily tokens"
            }
          />
          {(p.policy.paused || usage.spent >= p.policy.monthly_inr) && (
            <p className="warning">
              {p.policy.paused ? "Paused" : "Paid budget exhausted or disabled"}{" "}
              · Manual entry remains available.
            </p>
          )}
        </>
      ) : (
        <p>Usage has not been reported.</p>
      )}
      <Row
        title="Retention review"
        sub={
          p.sources.filter((s) => s.date < cutoff).length +
          " versions older than " +
          p.policy.retention +
          " days · review before purging"
        }
        on={() => go("Standups")}
      />
      {owner && modelCheck && (
        <section className="subcard">
          <strong>Sarvam connection</strong>
          {lastCheck && (
            <p>
              Last Sarvam request ·{" "}
              {lastCheck.prompt.startsWith("brief-answer-")
                ? "Brief answer"
                : lastCheck.prompt.startsWith("standup-lines-")
                  ? "Standup analysis"
                  : "Connection test"}{" "}
              · {lastCheck.model} ·{" "}
              {lastCheck.result === "complete: validated_output"
                ? "Response validated"
                : lastCheck.result}{" "}
              · {lastCheck.tokens} tokens · {lastCheck.latency} ms
            </p>
          )}
          <p>
            The connection check uses credits and sends no workspace data.
            Tests, brief questions and standup analyses share an estimated ₹1
            monthly limit per project.
          </p>
          {(!p.policy.sarvamApproved || !p.policy.monthly_inr) && (
            <p>
              Set a positive budget and enable Sarvam requests in Usage and
              policy.
            </p>
          )}
          <button
            disabled={
              busy ||
              p.policy.paused ||
              !p.policy.sarvamApproved ||
              !p.policy.monthly_inr
            }
            onClick={() => modelCheck()}
          >
            Test Sarvam
          </button>
        </section>
      )}
      {(owner || current(p).role === "Lead") && (
        <section className="subcard">
          <strong>Local background worker</strong>
          <p>
            Queue a durable diagnostic without model calls. Refresh status after
            the worker runs.
          </p>
          <div className="row">
            <button
              disabled={busy || p.policy.paused}
              onClick={() => send({ type: "jobCheck" })}
            >
              Queue worker check
            </button>
            {owner && service?.reconcileRuns && (
              <button
                disabled={busy || reconciling}
                onClick={async () => {
                  setReconciling(true);
                  setReconcileNote("");
                  try {
                    const res = await service.reconcileRuns!(p.id, 300);
                    setReconcileNote(
                      res.reconciled
                        ? "Reconciled " + res.reconciled + " stalled run(s)."
                        : "No timed-out running model runs found.",
                    );
                    if (res.reconciled) refresh();
                  } catch {
                    setReconcileNote("Run reconciliation failed.");
                  } finally {
                    setReconciling(false);
                  }
                }}
              >
                {reconciling ? "Reconciling…" : "Reconcile stalled runs"}
              </button>
            )}
          </div>
          {reconcileNote && <p role="status">{reconcileNote}</p>}
        </section>
      )}

      {!jobs.length && <Empty text="No jobs in this project" />}
      {jobs.map((j) => (
        <section key={j.id} className="subcard">
          <strong>
            {j.source} · {j.status}
          </strong>
          <p>{j.detail}</p>
          <small>
            {j.id} · {j.attempts} attempts
          </small>
          {j.deadLetter && (
            <p>
              Dead letter · automatic retry limit reached or input rejected.
              Retained for review.
            </p>
          )}
          {owner && j.retryable && (
            <button
              disabled={busy || p.policy.paused}
              onClick={() =>
                send({ type: "recovery", id: j.id, action: "retry" })
              }
            >
              Retry now
            </button>
          )}
        </section>
      ))}
    </Panel>
  );
}
