import { useEffect, useRef, useState } from "react";
import { useApp } from "../components/ui";
import { ongoing, states, updateSessions } from "../services/meetings";
import type { Meeting, MeetingCommand } from "../services/meetings";
import { reviewDraft } from "../services/transcript";

export function LiveMeetings({
  enabled,
  draftBusy,
  onReview,
  onConfigured,
}: {
  enabled: boolean;
  draftBusy: boolean;
  onReview: (draft: string) => void;
  onConfigured: (project: string) => void;
}) {
  const { p, service, go, refresh, openSourceReview } = useApp();
  const [autoReview, supportAutoReview] = useState(false);
  const [rows, setRows] = useState<Meeting[]>([]);
  const [configured, configure] = useState<boolean | undefined>(undefined);
  const [busy, wait] = useState(false);
  const [notice, tell] = useState("");
  const [watch, monitor] = useState(true);
  const lock = useRef(false);
  const alive = useRef(true);
  const connected = p.capabilities?.some((cap) =>
    ["GitHub App", "Plane"].includes(cap.name) && cap.enabled && cap.available,
  );
  const botAvailable = p.capabilities?.some((cap) => cap.action === "meeting" && cap.available);
  const allowed = enabled && !p.policy.paused;
  const active = rows.find(ongoing);
  const list = service.meetingSessions;
  const send = service.meetingAction;

  useEffect(() => {
    alive.current = true;
    const controller = new AbortController();
    list?.(p.id, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          configure(data.configured);
          supportAutoReview(data.autoReview === true);
          onConfigured(data.configured ? p.id : "");
          setRows(data.sessions);
        }
      })
      .catch(() => {
        if (!controller.signal.aborted)
          tell("Could not load meeting sessions. Refresh Settings to retry.");
      });
    return () => {
      alive.current = false;
      controller.abort();
    };
  }, [p.id, list, onConfigured]);

  async function run(cmd: MeetingCommand) {
    if (!send || lock.current) return;
    lock.current = true;
    wait(true);
    tell("");
    try {
      const next = await send(p.id, cmd);
      if (!alive.current) return;
      setRows((current) => updateSessions(current, next));
      monitor(true);
      if (cmd.action === "import" && next.segments) {
        onReview(reviewDraft(next.segments));
        tell("Draft ready below. Review the transcript before saving.");
      }
      if (next.state === "deleted") tell(states.deleted);
    } catch (error) {
      if (!alive.current) return;
      monitor(false);
      tell(
        error instanceof Error
          ? error.message
          : "Could not confirm provider status.",
      );
      if (cmd.action === "join") {
        // Recover a committed receipt if the response was lost. Never repeat a join.
        const data = await list?.(p.id).catch(() => undefined);
        if (data && alive.current) setRows(data.sessions);
      }
    } finally {
      lock.current = false;
      if (alive.current) wait(false);
    }
  }

  useEffect(() => {
    if (
      !list ||
      busy ||
      !rows.some((row) => row.delivery === "pending" && row.state !== "failed")
    )
      return;
    const controller = new AbortController();
    const timer = setInterval(async () => {
      if (document.hidden) return;
      try {
        const data = await list(p.id, controller.signal);
        if (!controller.signal.aborted) setRows(data.sessions);
      } catch {
        if (!controller.signal.aborted)
          tell(
            "Unable to refresh the background import. Check Settings again.",
          );
      }
    }, 30000);
    return () => {
      controller.abort();
      clearInterval(timer);
    };
  }, [p.id, list, busy, rows]);

  useEffect(() => {
    if (active?.delivery === "pending") return;
    if (!active || !watch || !allowed || !configured || busy) return;
    const timer = setTimeout(() => {
      if (!document.hidden)
        void run({ action: "status", session: active.session });
      else monitor(false);
    }, 30000);
    return () => clearTimeout(timer);
  }, [active, watch, allowed, configured, busy]);


  return (
    <section className="subcard" aria-label="Live meeting captions">
      <div className="between">
        <strong>Live meeting captions</strong>
        {configured && <small>Recall.ai · Teams, Meet or Zoom</small>}
      </div>
      {configured === undefined && !notice && (
        <p role="status">Checking provider settings…</p>
      )}
      {configured === false && (
        <p>
          Live joining requires an approved Recall.ai workspace. The browser
          extension can capture visible captions without a bot.
        </p>
      )}
      {configured !== undefined && (!configured || !connected || !allowed) && (
        <details>
          <summary>Hosted meeting setup</summary>
          <ul>
            <li>{configured ? "Recall is connected to this project." : "Configure Recall for this project on the API and worker."}</li>
            <li>{connected ? "Project integration enabled." : "Enable GitHub App or Plane for this project."}</li>
            <li>{enabled ? "Meeting bot enabled." : botAvailable
              ? "Enable Meeting bot in Integrations." : "Set PB_ENABLE_BOT=1 on the server."}</li>
            {p.policy.paused && <li>Resume automation before joining.</li>}
          </ul>
          {!configured && (
            <>
              <p>Set these values in the private project .env file. Keep the key out of chat and browser forms.</p>
              <code style={{ overflowWrap: "anywhere" }}>PB_RECALL_PROJECT={p.id}</code>
              <p>Set PB_RECALL_REGION to the region of your Recall workspace and RECALL_API_KEY to its API key. Restart the API and worker together.</p>
            </>
          )}
          <button type="button" onClick={() => go("Standups")}>Use browser captions instead</button>
        </details>
      )}
      {allowed && connected && configured && !active && (
        <form
          onSubmit={(event) => {
            event.preventDefault();
            const form = event.currentTarget;
            const url = String(new FormData(form).get("meeting")).trim();
            const automatic = new FormData(form).has("autoReview");
            form.reset();
            void run({
              action: "join",
              url,
              session: crypto.randomUUID(),
              consent: true,
              approve_cost: true,
              ...(automatic ? { auto_review: true as const } : {}),
            });
          }}
        >
          <label>
            Meeting link
            <input
              type="url"
              required
              name="meeting"
              autoComplete="off"
              maxLength={4096}
              placeholder="https://meet.google.com/…"
            />
          </label>
          <p>
            Recall.ai receives the link and processes native captions. Enable
            captions in the call. Video recording is disabled. Provider
            retention is set to 24 hours after processing.
          </p>
          <label className="check-item">
            <input type="checkbox" required /> The host and all participants
            consent to a visible bot and hosted caption processing.
          </label>
          <label className="check-item">
            <input type="checkbox" required /> I approve provider charges for
            this call, separate from the AI budget.
          </label>
          {autoReview && (
            <label className="check-item">
              <input name="autoReview" type="checkbox" /> I have permission to
              save captions in this project and queue extraction when the call
              ends, even if I close this tab. Proposed changes still need
              review.
            </label>
          )}
          <button className="primary" disabled={busy}>
            Join with caption bot
          </button>
        </form>
      )}
      {active &&
        active.delivery !== "pending" &&
        watch &&
        allowed &&
        configured && (
          <p>
            Checking every 30 seconds while Settings is visible. If you leave
            this tab, use Check status to resume.
          </p>
        )}
      {rows.map((row) => (
        <div key={row.session} className="subcard">
          <strong>{row.host}</strong> · {new Date(row.created).toLocaleString()}
          <p role="status">{states[row.state]}</p>
          {row.delivery === "pending" && row.state !== "failed" && (
            <div>
              <p>
                {allowed && configured
                  ? "Background import enabled. The worker checks for completed captions every 30 seconds."
                  : "Background import paused."}
              </p>
              <button
                disabled={busy}
                onClick={() =>
                  run({ action: "cancel_delivery", session: row.session })
                }
              >
                Switch to manual import
              </button>
            </div>
          )}
          {row.delivery === "saved" && (
            <div>
              <p>Transcript saved. Extraction was queued for review.</p>
              <button
                onClick={() => {
                  refresh();
                  if (row.source) openSourceReview(row.source);
                  else go("Approvals");
                }}
              >
                Open approvals
              </button>
            </div>
          )}
          {row.delivery === "manual" && row.state !== "failed" && (
            <p>
              Manual import selected. Review the transcript when the call
              finishes.
            </p>
          )}
          <div className="row">
            {ongoing(row) && (
              <button
                disabled={!configured || busy}
                onClick={() => run({ action: "status", session: row.session })}
              >
                Check status
              </button>
            )}
            {ongoing(row) &&
              row.state !== "processing" &&
              row.state !== "leaving" && (
                <button
                  disabled={!configured || busy}
                  onClick={() => run({ action: "leave", session: row.session })}
                >
                  Leave call
                </button>
              )}
            {row.state === "finished" &&
              (!row.delivery || row.delivery === "manual") && (
                <button
                  className="primary"
                  disabled={!allowed || !configured || busy || draftBusy}
                  onClick={() =>
                    run({ action: "import", session: row.session })
                  }
                >
                  Review transcript
                </button>
              )}
            {row.state === "finished" &&
              (!row.delivery || row.delivery === "manual") &&
              draftBusy && (
                <small>
                  Finish the current draft before importing another.
                </small>
              )}
            {["failed", "finished"].includes(row.state) && (
              <button
                className="danger"
                disabled={!configured || busy}
                onClick={() => {
                  if (
                    confirm(
                      "Delete the provider’s meeting media permanently? Saved ProjectBrain sources are separate.",
                    )
                  )
                    void run({
                      action: "delete",
                      session: row.session,
                      consent: true,
                    });
                }}
              >
                Delete provider media
              </button>
            )}
          </div>
        </div>
      ))}
      {notice && <p role="status">{notice}</p>}
    </section>
  );
}
