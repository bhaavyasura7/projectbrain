import { useState } from "react";
import { useApp } from "../components/ui";
import { CalendarClock } from "../components/icons";
import { current, day, lead } from "../services/domain";
import { upcoming } from "../services/watch";

export function DeliveryWatch() {
  const { p, show, watchBlockers, watchingBlockers, busy } = useApp();
  const [expanded, toggle] = useState(false);
  if (!lead(p)) return null;
  const items = upcoming(p, day(p.zone));
  const urgent = items.filter((i) => i.reasons.length || i.when === "Overdue");
  return (
    <section className="panel delivery-watch" aria-label="Deadline watch">
      <div className="between">
        <div className="row">
          <span className="agent-symbol">
            <CalendarClock size={19} />
          </span>
          <div>
            <strong>Deadline watch</strong>
            <small>
              {items.length
                ? items.length +
                  " due or overdue · " +
                  urgent.length +
                  " need attention"
                : "No open deadlines through the next 3 days"}
            </small>
          </div>
        </div>
        <div className="row">
          {items.length > 0 && (
            <button aria-expanded={expanded} onClick={() => toggle(!expanded)}>
              {expanded ? "Hide deadlines" : "Review deadlines"}
            </button>
          )}
          {watchBlockers && !p.policy.paused && (
            <button
              aria-pressed={!!watchingBlockers}
              disabled={busy}
              onClick={() => watchBlockers(!watchingBlockers)}
            >
              {watchingBlockers ? "Stop watching" : "Watch on Today · 30 s"}
            </button>
          )}
        </div>
      </div>
      {typeof p.deliveryAgent === "boolean" && (
        <div className="subcard">
          <strong>
            Background follow-ups ·{" "}
            {p.deliveryAgent ? (p.policy.paused ? "Paused" : "On") : "Off"}
          </strong>
          <p>
            Every minute, the worker opens unanswered blocker questions in Inbox
            and proposes dependency date changes in Approvals. It runs with this
            tab closed. No external messages or automatic date changes.
          </p>
          {p.deliveryAgent && !p.policy.paused && (
            <small role="status">
              {p.deliveryChecked
                ? "Last worker check · " +
                  new Date(p.deliveryChecked).toLocaleString()
                : "Waiting for the first background check. Refresh to see the latest status."}
            </small>
          )}
          {current(p).role === "Owner" && (
            <WatchSettings
              key={JSON.stringify([
                p.id,
                p.deliveryAgent,
                p.assignmentWatch,
                p.digestHour,
              ])}
            />
          )}
        </div>
      )}
      {watchingBlockers && (
        <p role="status">
          Checking blockers, assignment risks and inbox updates every 30 seconds
          while Today is visible and idle.
        </p>
      )}
      {expanded && (
        <>
          <p>
            Overdue work and deadlines through the next 3 calendar days ·{" "}
            {p.zone}
          </p>
          {items.map(({ task, reasons, when }) => (
            <button
              className="watch-entry"
              key={task.id}
              onClick={() => show({ name: "Task details", t: task })}
            >
              <strong>
                {task.id} · {task.title}
              </strong>
              <span>{[when, ...reasons].join(" · ")}</span>
            </button>
          ))}
        </>
      )}
    </section>
  );
}

function WatchSettings() {
  const { p, send, busy } = useApp();
  const [assignments, propose] = useState(p.assignmentWatch ?? false);
  const [hour, schedule] = useState(p.digestHour ?? -1);
  const supported = p.assignmentWatch !== undefined;
  const changed =
    assignments !== p.assignmentWatch || hour !== (p.digestHour ?? -1);
  return (
    <>
      {supported && (
        <details>
          <summary>
            {assignments
              ? "Assignment proposals on"
              : "Assignment proposals off"}
            {" · "}
            {hour < 0
              ? "Daily summary off"
              : "Inbox at " + String(hour).padStart(2, "0") + ":00"}
          </summary>
          <label className="check-item">
            <input
              type="checkbox"
              checked={assignments}
              onChange={(event) => propose(event.target.checked)}
            />
            Propose an owner when exactly one teammate fits the skills, dates
            and capacity.
          </label>
          <small>
            Up to five proposals per check. A lead reviews each proposal and the
            teammate must accept it.
          </small>
          <label>
            Daily Inbox summary · {p.zone}
            <select
              value={hour}
              onChange={(event) => schedule(Number(event.target.value))}
            >
              <option value={-1}>Off</option>
              {Array.from({ length: 24 }, (_, value) => (
                <option key={value} value={value}>
                  {String(value).padStart(2, "0")}:00
                </option>
              ))}
            </select>
          </label>
          <small>
            Project members see counts for blockers, overdue work, deadlines and
            unassigned tasks. The first check after this hour posts the summary.
          </small>
        </details>
      )}
      <div className="row">
        {(!p.deliveryAgent || (supported && changed)) && (
          <button
            disabled={busy || p.policy.paused}
            onClick={() =>
              send({
                type: "deliveryAgent",
                enabled: true,
                ...(supported
                  ? { assignments, digestHour: hour < 0 ? null : hour }
                  : {}),
              })
            }
          >
            {p.deliveryAgent ? "Save and check now" : "Enable and check now"}
          </button>
        )}
        {p.deliveryAgent && (
          <button
            disabled={busy}
            onClick={() => send({ type: "deliveryAgent", enabled: false })}
          >
            Turn off background follow-ups
          </button>
        )}
      </div>
    </>
  );
}
