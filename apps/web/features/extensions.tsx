import { CalendarImport } from "./calendar-import";
import { LiveMeetings } from "./live-meetings";
import { reviewDraft } from "../services/transcript";
import { calendarInput } from "../services/calendar-input";
import { SegmentEditor } from "./verification";
import { useEffect, useState } from "react";
import type { Capability } from "../services/contracts";
import { current, uid, day, now } from "../services/domain";
import { useApp, Panel, Row, Field } from "../components/ui";

export function GitHubControls() {
  const { p, service, refresh } = useApp();
  const owner = current(p).role === "Owner";
  const [repo, setRepo] = useState(p.githubRepo || "");
  const [token, setToken] = useState("");
  const [busy, setBusy] = useState(false);
  const [msg, setMsg] = useState("");

  useEffect(() => {
    setRepo(p.githubRepo || "");
  }, [p.id, p.githubRepo]);

  const activity = p.githubActivity;

  async function submitRepo(sync: boolean) {
    const target = repo.trim();
    if (!target) return;
    setBusy(true);
    setMsg("");
    try {
      if (sync && service?.syncGithub) {
        const res = await service.syncGithub(
          p.id,
          target,
          token.trim() || undefined,
        );
        setToken("");
        setMsg(
          `Synced ${res.repository} (${res.summary.commits.length} commits, ${res.summary.pulls.length} PRs, ${res.evidence_recorded} task evidence)`,
        );
      } else if (service?.bindGithub) {
        const res = await service.bindGithub(p.id, target);
        setMsg("Bound GitHub repository " + res.repository);
      }
      refresh();
    } catch (err) {
      setMsg(
        err instanceof Error
          ? err.message
          : "Failed to connect GitHub repository",
      );
    } finally {
      setBusy(false);
    }
  }

  async function syncBound() {
    if (!service?.syncGithub) return;
    setBusy(true);
    setMsg("");
    try {
      const res = await service.syncGithub(
        p.id,
        undefined,
        token.trim() || undefined,
      );
      setToken("");
      setMsg(
        `Synced ${res.repository} (${res.summary.commits.length} commits, ${res.summary.pulls.length} PRs, ${res.evidence_recorded} task evidence)`,
      );
      refresh();
    } catch (err) {
      setMsg(
        err instanceof Error ? err.message : "Failed to sync GitHub repository",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <p>
        Bound repository: <strong>{p.githubRepo || "Not bound yet"}</strong> ·
        Webhook URL: <code>/webhooks/github</code>
      </p>
      {owner && (service?.syncGithub || service?.bindGithub) ? (
        <form
          onSubmit={(e) => {
            e.preventDefault();
            submitRepo(Boolean(service?.syncGithub));
          }}
        >
          <div className="pair">
            <label>
              GitHub repository URL or owner/repo
              <input
                required
                value={repo}
                onChange={(e) => setRepo(e.target.value)}
                placeholder="Paste your repository URL"
              />
            </label>
            {service?.syncGithub && (
              <label>
                Read-only token (optional, private repos)
                <input
                  type="password"
                  autoComplete="off"
                  value={token}
                  onChange={(e) => setToken(e.target.value)}
                  placeholder="Blank for public repos · never saved"
                />
              </label>
            )}
          </div>
          <div className="row">
            <button disabled={busy || p.policy.paused}>
              {service?.syncGithub
                ? "Bind repository & sync"
                : "Bind repository"}
            </button>
            {service?.syncGithub && service?.bindGithub && (
              <button
                type="button"
                disabled={busy || p.policy.paused || !repo.trim()}
                onClick={() => submitRepo(false)}
              >
                Save without syncing
              </button>
            )}
            {p.githubRepo && service?.syncGithub && (
              <button
                type="button"
                disabled={busy || p.policy.paused}
                onClick={syncBound}
              >
                Sync now
              </button>
            )}
          </div>
          {msg && <p role="status">{msg}</p>}
        </form>
      ) : (
        !owner && (
          <p className="subtle">
            Only the project Owner can bind or sync a GitHub repository.
          </p>
        )
      )}
      {activity && (
        <div className="subcard">
          <p>
            <strong>{activity.repository}</strong> · default branch{" "}
            <code>{activity.defaultBranch}</code> · synced{" "}
            {activity.syncedAt.slice(0, 19).replace("T", " ")} UTC
          </p>
          {activity.description && <p>{activity.description}</p>}
          {activity.commits.slice(0, 4).map((c) => (
            <Row
              key={c.sha}
              title={c.message || c.sha.slice(0, 7)}
              sub={[c.sha.slice(0, 7), c.author, c.date.slice(0, 10)]
                .filter(Boolean)
                .join(" · ")}
            />
          ))}
          {activity.pulls.slice(0, 4).map((pr) => (
            <Row
              key={String(pr.number) + pr.sha}
              title={`PR #${pr.number ?? "?"} · ${pr.title}`}
              sub={[pr.merged ? "merged" : pr.state, pr.ref, pr.sha.slice(0, 7)]
                .filter(Boolean)
                .join(" · ")}
            />
          ))}
          {activity.runs.slice(0, 4).map((r) => (
            <Row
              key={r.id || r.name}
              title={`CI · ${r.name}`}
              sub={[r.conclusion || r.status, r.branch, r.sha.slice(0, 7)]
                .filter(Boolean)
                .join(" · ")}
            />
          ))}
        </div>
      )}
    </>
  );
}

export function GitHubPanel() {
  const { p } = useApp();
  const cap = (p.capabilities ?? []).find((c) => c.name === "GitHub App");
  if (!cap?.available) return null;
  return (
    <Panel title="GitHub repository">
      <GitHubControls />
    </Panel>
  );
}

export function Extensions() {
  const { p, send, service, refresh } = useApp();
  const [message, set] = useState(""),
    [busy, wait] = useState(false),
    [calendarNotice, setCalendarNotice] = useState(""),
    [transcript, edit] = useState(""),
    [queue, setQueue] = useState(false),
    [liveProject, setLiveProject] = useState(""),
    [planeTask, setPlaneTask] = useState(p.tasks[0]?.id || ""),
    [planeWorkspace, setPlaneWorkspace] = useState(""),
    [planeExternalId, setPlaneExternalId] = useState(""),
    [khojQuery, setKhojQuery] = useState(""),
    [khojHits, setKhojHits] = useState<
      {
        kind: string;
        id: string;
        title?: string;
        quote?: string;
        source?: string;
      }[]
    >([]);
  const capabilities = p.capabilities ?? [];
  const owner = current(p).role === "Owner";
  const leadRole = owner || current(p).role === "Lead";
  const planeStale = Boolean(
    p.connections?.some((c) => c.name === "Plane" && c.stale),
  );
  const queueExtraction = leadRole && !p.policy.paused && queue;
  const isDraft = (cap: Capability) =>
    ["capture", "transcribe", "import"].includes(cap.action);
  async function run(cap: Capability, input: FormData) {
    if (isDraft(cap) && transcript.trim()) {
      set("Save or discard your current draft before importing another.");
      return;
    }
    wait(true);
    set("");
    try {
      if (cap.action === "calendar") {
        setCalendarNotice("");
        try {
          input.set("input", calendarInput(String(input.get("input"))));
        } catch {
          setCalendarNotice(
            "Enter a JSON array of up to 200 intervals with start and end times.",
          );
          return;
        }
      }
      const result = await service.extension(p.id, cap, input);
      if (cap.action === "calendar") {
        const data = JSON.parse(await result.text());
        setCalendarNotice(
          data.busy_intervals.length
            ? `Saved ${data.total_busy_hours} busy hours across ${data.busy_intervals.length} merged intervals. Planning counts only verified weekdays, up to the daily limit.`
            : "Calendar cleared. Your verified hours still apply.",
        );
        refresh();
        return;
      }
      if (isDraft(cap)) {
        const data = JSON.parse(await result.text());
        edit(reviewDraft(data.segments));
        setQueue(false);
        set("Draft ready. Check speaker names and wording before saving.");
        if (cap.action === "transcribe") refresh();
      } else if (cap.action === "meeting") {
        set(
          "Consent recorded. No call was joined. Use caption capture for a live transcript.",
        );
        refresh();
      } else if (cap.action === "export") {
        const url = URL.createObjectURL(result),
          a = document.createElement("a");
        a.download =
          cap.name +
          "-export" +
          (result.type.includes("calendar") ? ".ics" : ".txt");
        a.href = url;
        a.click();
        setTimeout(() => URL.revokeObjectURL(url), 2000);
      } else {
        set("Request received. Check Audit & runs.");
        refresh();
      }
    } catch {
      if (cap.action === "calendar") {
        setCalendarNotice(
          "Calendar update unconfirmed. Check the timestamps and your connection, then retry.",
        );
        return;
      }
      set("Service unavailable. Standups still accepts manual transcripts.");
    } finally {
      wait(false);
    }
  }
  return (
    <>
      <Row
        title={
          p.connections?.some((c) => c.name === "Plane" && c.enabled)
            ? "Plane mirror"
            : "Local task store"
        }
        sub="Core"
      />
      <Row title="Internal calendar" sub="Core" />

      {owner && service?.meetingSessions && service.meetingAction && (
        <LiveMeetings
          key={p.id + "/" + p.me}
          enabled={
            !!capabilities.find(
              (c) => c.action === "meeting" && c.enabled && c.available,
            )
          }
          draftBusy={busy || !!transcript.trim()}
          onConfigured={setLiveProject}
          onReview={(draft) => {
            edit((current) => (current.trim() ? current : draft));
            setQueue(false);
          }}
        />
      )}
      {[
        "GitHub App",
        "Plane",
        "Audio transcription",
        "ICS export",
        "Notification digest",
        "Meetily",
        "Khoj",
        "Google free/busy",
        "Browser clip",
        "VS Code",
        "PWA",
        "MCP",
        "Meeting bot",
      ].map((name, i) => {
        if (false) return null;
        const cap = capabilities.find((c) => c.name === name);
        if (!cap?.available)
          return (
            <Row
              key={name}
              title={name}
              sub={i < 5 ? "P1 · disabled" : "P2 · capability locked"}
            />
          );
        return (
          <details key={name} open={name === "GitHub App" || cap.enabled}>
            <summary>
              {name} · {cap.enabled ? "Enabled" : "Disconnected"}
            </summary>
            <p>
              {cap.description} · Scope: {cap.scope}
            </p>
            {owner && (
              <button
                onClick={() =>
                  send({
                    type: "integrations",
                    adapter: name,
                    enabled: !cap.enabled,
                    scope: cap.scope,
                  })
                }
              >
                {cap.enabled ? "Disconnect" : "Enable listed scope"}
              </button>
            )}
            {(cap.enabled || name === "GitHub App") &&
              cap.action === "configure" && (
                <div className="subcard">
                  {name === "GitHub App" && <GitHubControls />}
                  {name === "Plane" && (
                    <>
                      <p>
                        Mirror state:{" "}
                        <strong>
                          {planeStale ? "Stale / paused" : "Connected"}
                        </strong>
                      </p>
                      <div className="row">
                        {owner && service?.planeCheck && (
                          <button
                            type="button"
                            disabled={busy}
                            onClick={async () => {
                              wait(true);
                              set("");
                              try {
                                const res = await service.planeCheck!(p.id);
                                set(
                                  res.reason ||
                                    (res.stale ? "Stale" : "Healthy"),
                                );
                                refresh();
                              } catch (err) {
                                set(
                                  err instanceof Error
                                    ? err.message
                                    : "Plane check failed",
                                );
                              } finally {
                                wait(false);
                              }
                            }}
                          >
                            Check mirror
                          </button>
                        )}
                      </div>
                      {leadRole && service?.planeSync && p.tasks.length > 0 && (
                        <form
                          onSubmit={async (e) => {
                            e.preventDefault();
                            wait(true);
                            set("");
                            try {
                              const res = await service.planeSync!(
                                p.id,
                                planeTask || p.tasks[0].id,
                                planeWorkspace.trim(),
                              );
                              set(
                                res.external_id
                                  ? "Synced " +
                                      res.task +
                                      " -> " +
                                      res.external_id
                                  : "Sync result: " + res.status,
                              );
                              refresh();
                            } catch (err) {
                              set(
                                err instanceof Error
                                  ? err.message
                                  : "Plane sync failed",
                              );
                            } finally {
                              wait(false);
                            }
                          }}
                        >
                          <div className="pair">
                            <Field
                              label="Task"
                              value={planeTask || p.tasks[0].id}
                              set={setPlaneTask}
                              options={p.tasks.map((t) => [
                                t.id,
                                t.id + " · " + t.title,
                              ])}
                            />
                            <Field
                              label="Workspace slug"
                              required
                              value={planeWorkspace}
                              set={setPlaneWorkspace}
                            />
                          </div>
                          <button
                            disabled={
                              busy ||
                              p.policy.paused ||
                              planeStale ||
                              !planeWorkspace.trim()
                            }
                          >
                            Push task to Plane
                          </button>
                        </form>
                      )}
                      {owner &&
                        service?.planeReconcile &&
                        p.tasks.length > 0 && (
                          <form
                            onSubmit={async (e) => {
                              e.preventDefault();
                              wait(true);
                              set("");
                              try {
                                const res = await service.planeReconcile!(
                                  p.id,
                                  planeTask || p.tasks[0].id,
                                  Boolean(planeExternalId.trim()),
                                  planeExternalId.trim() || undefined,
                                );
                                set(
                                  "Reconciled " +
                                    res.task +
                                    " (" +
                                    res.status +
                                    ")",
                                );
                                refresh();
                              } catch (err) {
                                set(
                                  err instanceof Error
                                    ? err.message
                                    : "Plane reconciliation failed",
                                );
                              } finally {
                                wait(false);
                              }
                            }}
                          >
                            <Field
                              label="External issue ID (blank if write did not land)"
                              value={planeExternalId}
                              set={setPlaneExternalId}
                            />
                            <button disabled={busy}>
                              Reconcile write lock
                            </button>
                          </form>
                        )}
                    </>
                  )}
                  {name === "Khoj" && service?.khojSearch && (
                    <>
                      <form
                        onSubmit={async (e) => {
                          e.preventDefault();
                          wait(true);
                          set("");
                          try {
                            const res = await service.khojSearch!(
                              p.id,
                              khojQuery,
                            );
                            setKhojHits(res.matches);
                          } catch {
                            set("Khoj search unavailable");
                          } finally {
                            wait(false);
                          }
                        }}
                      >
                        <Field
                          label="Scoped search query"
                          value={khojQuery}
                          set={setKhojQuery}
                          required
                        />
                        <button disabled={busy || !khojQuery.trim()}>
                          Search via Khoj
                        </button>
                      </form>
                      {khojHits.map((m) => (
                        <Row
                          key={m.kind + ":" + m.id}
                          title={m.title || m.quote || m.id}
                          sub={m.kind + (m.source ? " · " + m.source : "")}
                        />
                      ))}
                    </>
                  )}
                </div>
              )}
            {cap.enabled &&
              cap.action !== "configure" &&
              !(cap.action === "meeting" && liveProject === p.id) && (
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    run(cap, new FormData(e.currentTarget));
                  }}
                >
                  {["import", "transcribe"].includes(cap.action) && (
                    <label>
                      Original source
                      <input
                        required
                        name="file"
                        type="file"
                        accept={
                          cap.action === "transcribe"
                            ? "audio/*"
                            : ".txt,.json,.vtt,.srt"
                        }
                      />
                    </label>
                  )}
                  {cap.action === "calendar" && (
                    <>
                      <CalendarImport key={JSON.stringify([p.id, p.me, p.zone])}
                        zone={p.zone} disabled={busy || p.policy.paused} />
                      {calendarNotice && <p role="status">{calendarNotice}</p>}
                    </>
                  )}
                  {["meeting", "capture"].includes(cap.action) && (
                    <label>
                      {cap.action === "meeting"
                        ? "Meeting URL · record consent only. No bot will join."
                        : "Selected captions or transcript text"}
                      <textarea required name="input" />
                    </label>
                  )}
                  {cap.action !== "calendar" && <>
                  {cap.action !== "export" && (
                    <label>
                      <input type="checkbox" name="consent" required />I confirm
                      consent for this operation
                      {cap.hosted
                        ? " and approved hosted processing with redaction"
                        : ""}
                      .
                    </label>
                  )}
                  <button
                    disabled={busy || p.policy.paused}
                    className="primary"
                  >
                    {busy
                      ? "Working…"
                      : cap.action === "meeting"
                          ? "Record consent"
                          : cap.action === "capture"
                            ? "Review captions"
                            : cap.action}
                  </button>
                  </>}
                </form>
              )}
          </details>
        );
      })}
      {owner &&
        p.recordings?.map((r) => (
          <Row
            key={r.id}
            title={r.name}
            sub={"Recording · expires " + r.expires}
          >
            <button
              disabled={busy}
              className="danger"
              onClick={async () => {
                if (
                  !confirm(
                    "Permanently delete the original recording? Saved transcripts have separate retention controls.",
                  )
                )
                  return;
                wait(true);
                try {
                  await service.deleteRecording(p.id, r.id);
                  set("Recording deleted.");
                  refresh();
                } catch {
                  set("Deletion unconfirmed. Refresh the recording list.");
                } finally {
                  wait(false);
                }
              }}
            >
              Delete recording
            </button>
          </Row>
        ))}
      {message && <p role="status">{message}</p>}
      {transcript && (
        <>
          <Field
            label="Review original-language segments and identify speakers"
            type="area"
            value={transcript}
            set={edit}
          />
          <SegmentEditor text={transcript} set={edit} />
          {leadRole && !p.policy.paused && (
            <label className="check-item">
              <input
                type="checkbox"
                checked={queue}
                onChange={(e) => setQueue(e.target.checked)}
              />
              Queue extraction after saving. Review suggestions in Approvals
              before changing tasks.
            </label>
          )}
          <button
            className="primary"
            disabled={busy || !transcript.trim() || transcript.length > 100000}
            onClick={async () => {
              if (
                await send(
                  {
                    type: "meetings",
                    ...(queueExtraction ? { queueExtraction: true } : {}),
                    source: {
                      id: uid(),
                      text: transcript,
                      at: now(),
                      revision: 0,
                      author: p.me,
                      consent: true,
                      date: day(p.zone),
                    },
                  },
                  queueExtraction ? "Approvals" : "Standups",
                )
              )
                edit("");
            }}
          >
            {queueExtraction
              ? "Save and queue extraction"
              : "Save reviewed source"}
          </button>
          <button onClick={() => edit("")}>Discard transcript</button>
        </>
      )}
    </>
  );
}
