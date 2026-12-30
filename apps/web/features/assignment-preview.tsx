import { useEffect, useRef, useState } from "react";
import { useApp, person } from "../components/ui";
import type { AllocationPreview } from "../services/contracts";

export function AssignmentPreview() {
  const { p, service, send, busy } = useApp();
  const [plan, setPlan] = useState<AllocationPreview>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), []);
  async function preview() {
    if (!service.previewAllocation || loading) return;
    const controller = new AbortController();
    active.current = controller;
    setLoading(true);
    setError("");
    setPlan(undefined);
    try {
      const result = await service.previewAllocation(
        p.id,
        p.version,
        controller.signal,
      );
      if (!controller.signal.aborted) setPlan(result);
    } catch (e) {
      if (!controller.signal.aborted)
        setError(e instanceof Error ? e.message : "Preview unavailable");
    } finally {
      if (!controller.signal.aborted) setLoading(false);
    }
  }
  const tasks = new Map(p.tasks.map((t) => [t.id, t]));
  return (
    <section className="assignment-preview" aria-label="Assignment preview">
      <button
        disabled={
          busy || loading || p.policy.paused || !service.previewAllocation
        }
        onClick={preview}
      >
        {loading
          ? "Comparing plans…"
          : plan
            ? "Recalculate"
            : "Preview assignments"}
      </button>
      {error && <p role="alert">{error}</p>}
      {plan && (
        <>
          <div className="plan-comparison" role="status">
            {(
              [
                ["Greedy baseline", plan.baseline],
                ["Coordinated plan", plan.selected],
              ] as const
            ).map(([label, counts]) => (
              <div key={label}>
                <small>{label}</small>
                <strong>{counts.total} matched</strong>
                <span>{counts.high} high priority</span>
              </div>
            ))}
          </div>
          <p>
            {plan.complete
              ? "Maximum task coverage within the batch limit, prioritizing high-priority work."
              : "Best plan found so far. A better combination may exist."}{" "}
            {plan.deferred > 0 &&
              plan.deferred + " tasks outside the first 500 were deferred."}
          </p>
          {plan.assignments.map(({ task, owner }) => (
            <div key={task} className="match-row">
              <span>
                {task} · {tasks.get(task)?.title}
              </span>
              <strong>
                {person(p, owner)} · {tasks.get(task)?.hours} h
              </strong>
            </div>
          ))}
          {plan.unassigned.length > 0 && (
            <details>
              <summary>{plan.unassigned.length} left unassigned</summary>
              {plan.unassigned.map(({ task, reason }) => (
                <p key={task}>
                  {task} · {reason}
                </p>
              ))}
            </details>
          )}
          {plan.assignments.length > 0 && (
            <button
              className="primary"
              disabled={busy || loading || p.policy.paused}
              onClick={async () => {
                const ok = await send(
                  { type: "autoAllocate", preview: plan.preview },
                  "Approvals",
                );
                if (!ok) setPlan(undefined);
              }}
            >
              Generate assignment proposals
            </button>
          )}
        </>
      )}
    </section>
  );
}
