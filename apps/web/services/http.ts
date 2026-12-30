import type {
  WorkspaceService,
  AllocationPreview,
  Project,
  Command,
  Session,
  MemorySearch,
  AnalysisResult,
} from "./contracts.ts";
export function endpoint(c: Command) {
  if (c.type === "jobCheck") return "/jobs/check";
  if (
    ["simulate", "githubFixture", "allocation", "exceptions"].includes(c.type) ||
    (c.type === "invitationActions" && c.action !== "revoke") ||
    (c.type === "recovery" && c.action !== "retry")
  ) throw Error("Unsupported command");
  const enc = encodeURIComponent;
  if (c.type === "candidateReview")
    return "/candidates/" + enc(c.id) + "/review";
  if (c.type === "proposals") return "/proposals/" + enc(c.id) + "/" + c.op;
  if (c.type === "extract") return "/standups/" + enc(c.id) + "/extract";
  if (c.type === "requirements" && c.item.revision)
    return "/requirements/" + enc(c.item.id) + "/versions";
  return "/" + c.type;
}
export function http(base: string): WorkspaceService {
  let csrf = "";
  const route = (id: string) => "/projects/" + encodeURIComponent(id);
  async function request<T>(
    path: string,
    body?: unknown,
    key?: string,
    signal?: AbortSignal,
    blob = false,
    renewed = false,
  ): Promise<T> {
    const timeout = path.endsWith("/brief/answer") || path.endsWith("/analysis") || path.endsWith("/runs/check") ? 35000 : 20000;
    const r = await fetch(base + path, {
      method: body ? "POST" : "GET",
      credentials: "include",
      cache: "no-store",
      signal: signal
        ? AbortSignal.any([signal, AbortSignal.timeout(timeout)])
        : AbortSignal.timeout(timeout),
      headers: body
        ? {
            "Content-Type": "application/json",
            "X-CSRF-Token": csrf,
            "Idempotency-Key": key || crypto.randomUUID(),
          }
        : {},
      body: body ? JSON.stringify(body) : undefined,
    });
    // Only a read-only brief rejected before retrieval is safe to repeat.
    if (path === "/brief" && r.status === 403 && !renewed &&
        (await r.json().catch(() => null))?.code === "stale_session") {
      const session = await request<Session>("/auth", undefined, undefined, signal);
      csrf = session.csrf;
      return request<T>(path, body, key, signal, blob, true);
    }
    if (!r.ok && (path.endsWith("/meeting-sessions") ||
        ([409, 422].includes(r.status) && (path.includes("/candidates/") || path.endsWith("/delegations"))))) {
      const detail = (await r.json().catch(() => null))?.detail;
      throw Error(typeof detail === "string" ? detail : "Check the current project and try again.");
    }
    if (path.endsWith("/analysis") && r.status === 404) {
      const detail = (await r.json().catch(() => null))?.detail;
      if (detail === "Not Found")
        throw Error("Standup analysis is missing from the API. Run bash scripts/activate-analysis.sh on the Docker host.");
    }
    if (path.endsWith("/analysis") && r.status === 422) {
      const detail = (await r.json().catch(() => null))?.detail;
      throw Error(typeof detail === "string" ? detail : "Check the selected line range.");
    }
    if (r.status === 422 && path.endsWith("/runs/check")) {
      const detail = (await r.json().catch(() => null))?.detail;
      if (detail === "Sarvam key missing from API environment")
        throw Error("Set SARVAM_API_KEY in the root .env and restart the API.");
    }
    if (r.status === 422 && path === "/projects") {
      const detail = (await r.json().catch(() => null))?.detail;
      if (typeof detail === "string") throw Error(detail);
      const field = Array.isArray(detail) ? detail[0]?.loc?.at(-1) : null;
      if (field === "name") throw Error("Project names must contain 1 to 120 characters.");
      if (field === "zone") throw Error("Invalid time zone");
      throw Error("Project creation failed. Check the project name and time zone.");
    }
    if (path.endsWith("/brief/answer") && r.status === 404)
      throw Error("Answer route unavailable. Check project access and rebuild the API with bash scripts/activate-analysis.sh.");
    if (path.endsWith("/brief/answer") && r.status === 422)
      throw Error("Check the selected records, question and Sarvam configuration.");
    if (!r.ok)
      throw Error(
        (
          {
            401: "Please sign in again",
            403: "Permission denied",
            404: "Record unavailable",
            409: "Stale revision · refresh before continuing",
            422: "Invalid fields · review your input",
          } as Record<number, string>
        )[r.status] || "Service unavailable · verify state before retrying",
      );
    return (
      blob ? await r.blob() : r.status === 204 ? undefined : await r.json()
    ) as T;
  }
  function scoped(id: string, p: Project) {
    if (
      p.id !== id ||
      !Array.isArray(p.members) ||
      !p.members.some((m) => m.id === p.me && m.active)
    )
      throw Error("Invalid project response");
    // Older API snapshots may still include retired simulation records.
    return {
      ...p,
      events: p.events?.filter((event) => event.origin !== "Signed fixture"),
      runs: p.runs?.filter((run) => run.model !== "fake-local"),
      verification: p.verification?.map((entry) => ({
        ...entry,
        checks: entry.checks.filter((check) => !check.label.endsWith(" (fixture)")),
      })),
    };
  }
  return {
    meetingSessions(project, signal) {
      return request<{configured: boolean; autoReview?: boolean; sessions: import("./meetings").Meeting[]}>(
        route(project) + "/meeting-sessions", { action: "list" }, undefined, signal,
      );
    },
    meetingAction(project, command) {
      return request<import("./meetings").Meeting>(route(project) + "/meeting-sessions", command);
    },
    previewAllocation(project, version, signal) {
      return request<AllocationPreview>(
        route(project) + "/allocation-preview?version=" + version, undefined, undefined, signal,
      );
    },
    answer(project, body) {
      return request<import("./brief").AnswerResult>(route(project) + "/brief/answer", body);
    },
    brief(project, actor, version, query, signal) {
      return request<import("./brief").Brief>("/brief", { project, actor, version, query }, undefined, signal);
    },
    analyze(id, source, input) {
      return request<AnalysisResult>(route(id) + "/standups/" + encodeURIComponent(source) + "/analysis", input);
    },
    memorySearch(id, query, asOf) {
      const params = new URLSearchParams({ q: query, k: "100" });
      if (asOf) params.set("as_of", asOf);
      return request<MemorySearch>(route(id) + "/memory?" + params.toString());
    },
    respond(id, accept) {
      return request("/auth/invitations/" + encodeURIComponent(id), { accept });
    },
    deleteRecording(project, id) {
      return request(
        route(project) + "/recordings/" + encodeURIComponent(id) + "/purge",
        {},
      );
    },
    async session() {
      const s = await request<Session>("/auth");
      csrf = s.csrf;
      return s;
    },
    async create(name, zone) {
      const canonical = zone === "Asia/Calcutta" ? "Asia/Kolkata" : zone;
      return (await request<{ id: string }>("/projects", { name, zone: canonical })).id;
    },
    async load(id, signal) {
      return scoped(
        id,
        await request<Project>(route(id), undefined, undefined, signal),
      );
    },
    async execute(id, v, c, key) {
      const r = await request<Project | { job: string }>(
        route(id) + endpoint(c),
        { expected_version: v, command: c },
        key,
      );
      if ("job" in r) {
        for (let i = 0; i < 30; i++) {
          await new Promise((resolve) => setTimeout(resolve, 1500));
          const job = await request<{ status: string }>(
            route(id) + "/runs/" + encodeURIComponent(r.job),
          );
          if (job.status === "completed") return this.load(id);
          if (["failed", "unknown"].includes(job.status)) break;
        }
        throw Error("Unconfirmed result · check runs before retrying");
      }
      return scoped(id, r);
    },
    export(id) {
      return request<Blob>(
        route(id) + "/export",
        undefined,
        undefined,
        undefined,
        true,
      );
    },
    async extension(id, cap, input) {
      if (!cap.available || !cap.enabled) throw Error("Capability disabled");
      const response = await fetch(
        base +
          route(id) +
          "/integrations/" +
          encodeURIComponent(cap.name) +
          "/" +
          cap.action,
        {
          method: "POST",
          credentials: "include",
          headers: {
            "X-CSRF-Token": csrf,
            "Idempotency-Key": crypto.randomUUID(),
          },
          signal: AbortSignal.timeout(90000),
          body: input,
        },
      );
      if (!response.ok)
        throw Error("Integration unavailable · use manual input");
      return response.blob();
    },
    modelCheck(id, provider) {
      if (provider !== "sarvam") throw Error("Explicit Sarvam selection required");
      return request(route(id) + "/runs/check", {
        operation: "extraction",
        provider,
      });
    },
    reconcileRuns(id, maxAgeSeconds = 300) {
      return request(route(id) + "/runs/reconcile", {
        max_age_seconds: maxAgeSeconds,
      });
    },
    retentionPreview(id) {
      return request(route(id) + "/retention/preview", {});
    },
    retentionPurge(id, expectedVersion) {
      return request(route(id) + "/retention/purge", {
        expected_version: expectedVersion,
      });
    },
    bindGithub(id, repository) {
      return request(route(id) + "/integrations/github/bind", { repository });
    },
    syncGithub(id, repository, token) {
      return request(route(id) + "/integrations/github/sync", {
        ...(repository ? { repository } : {}),
        ...(token ? { token } : {}),
      });
    },
    planeCheck(id) {
      return request(route(id) + "/integrations/plane/check", {});
    },
    planeSync(id, task, workspace = "default") {
      return request(route(id) + "/integrations/plane/sync", {
        task,
        workspace,
      });
    },
    planeReconcile(id, task, appliedRemotely, externalId) {
      return request(route(id) + "/integrations/plane/reconcile", {
        task,
        applied_remotely: appliedRemotely,
        ...(externalId ? { external_id: externalId } : {}),
      });
    },
    khojSearch(id, query) {
      return request(
        route(id) + "/integrations/khoj/search?q=" + encodeURIComponent(query),
      );
    },
    calendarIcs(id) {
      return request<Blob>(
        route(id) + "/calendar.ics",
        undefined,
        undefined,
        undefined,
        true,
      );
    },
    async digestText(id) {
      const blob = await request<Blob>(
        route(id) + "/digest",
        undefined,
        undefined,
        undefined,
        true,
      );
      return blob.text();
    },
    async signOut() {
      await request("/auth/logout", {});
    },
  };
}
