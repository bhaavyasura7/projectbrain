import { useState } from "react";
import { person, useApp } from "../components/ui";
import { UserRoundPlus } from "../components/icons";
import { assignmentCommand, assignmentSuggestion } from "../services/standup-assignment";
import type { PlanItem } from "../services/standup-plan";

export function StandupAssignment({ item }: { item: PlanItem }) {
  const { p, send, busy, show, go } = useApp();
  const { recorded, eligible, suggested, due, reason, exclusions } = assignmentSuggestion(p, item);
  const [owner, select] = useState(suggested);
  const [confirmed, confirm] = useState(false);
  const command = assignmentCommand(p, item, owner, confirmed);
  const { task, candidate } = item;
  const member = eligible.find((m) => m.id === owner);

  return (
    <section className="standup-assignment" aria-label="Standup assignment">
      <div className="between">
        <h3><UserRoundPlus size={18} /> {recorded ? "Assign confirmed work" : "Turn this commitment into an assignment"}</h3>
        <small>{task.id} · {task.hours == null ? "Estimate needed" : task.hours + " h"}</small>
      </div>
      {reason ? (
        <>
          <p role="status">{suggested && <strong>{person(p, suggested)} · </strong>}{reason}</p>
          <div className="row">
            <button onClick={() => show({ name: "Task details", t: task })}>Inspect task</button>
            <button onClick={() => go("Team capacity")}>Review capacity</button>
          </div>
        </>
      ) : (
        <>
          <div className="standup-columns">
            <div>
              {recorded ? (
                <strong>{person(p, owner)} · confirmed owner</strong>
              ) : (
                <label>
                  {suggested ? "Suggested from the speaker" : "Choose the confirmed teammate"}
                  <select value={owner} onChange={(event) => {
                    select(event.target.value);
                    confirm(false);
                  }}>
                    <option value="">Choose a teammate</option>
                    {eligible.map((m) => <option key={m.id} value={m.id}>{m.name}</option>)}
                  </select>
                </label>
              )}
              <p>{member ? "Verified skills, availability and capacity" : "No unique speaker match. Confirm the person first."}</p>
            </div>
            <div>
              <small>{recorded ? "Confirmed due date" : candidate.due ? "Standup due date" : "Task due date · confirm with the speaker"}</small>
              <h3>{due}</h3>
              <p>{task.skills || "No specific skills required"} · {task.start} to {task.date}</p>
            </div>
          </div>
          <label className="check-item">
            <input type="checkbox" checked={confirmed} disabled={!member}
              onChange={(e) => confirm(e.target.checked)} />
            I confirmed the owner and deadline. The lead must approve and the assignee must accept.
          </label>
          <div className="row">
            <button className="primary" disabled={busy || !command}
              onClick={() => command && send(command, "Approvals")}>
              {recorded ? "Propose assignment" : "Confirm commitment and propose assignment"}
            </button>
          </div>
        </>
      )}
      {exclusions.length > 0 && (
        <details>
          <summary>Why other teammates are unavailable</summary>
          {exclusions.map((o) => <p key={o.owner}>{person(p, o.owner)} · {o.reason}</p>)}
        </details>
      )}
    </section>
  );
}
