# Backend handoff

**Backend continuation:** B01–B05 now have a partial implementation in `services/api`. See [BACKEND.md](BACKEND.md) for startup, supported paths and outstanding verification. The remainder of this document is the original frontend contract handoff; it describes planned behavior, not a claim that every API is implemented.

The contract is a proposal for the web boundary. The archive specified route families but no implemented DTOs, auth exchange or OpenAPI document. Align this draft with FastAPI before deployment. The browser never calls a provider, task store or worker directly.

## Select a service

Copy apps/web/.env.example to apps/web/.env.local. Set NEXT_PUBLIC_API_BASE to a same-origin path such as /api behind a reverse proxy, without a trailing slash. Restart or rebuild. An empty value selects /api. Keep secrets out of public environment variables.

WorkspaceService in services/contracts.ts is the replaceable port. services/http.ts is the fetch implementation. Map DTOs there if FastAPI uses separate reads instead of the aggregate. The draft contracts/web.openapi.json derives schemas from the TypeScript types using schema.mjs. It describes browser traffic only. The API owns internal entity, worker, event, provider and webhook contracts.

| Method | Behavior |
|---|---|
| session | GET /auth returns authorized project summaries and a CSRF token. A sign-in link on error targets /auth/login for server redirect. |
| create | POST /projects with name and IANA zone returns an id. |
| load | GET /projects/{project} returns a permission-filtered Project with current actor, display collections and version. Supply empty arrays for withheld collections. |
| execute | POST the route selected by endpoint(command) with expected_version and command. Return the next snapshot or a job handle. |
| export | GET /projects/{project}/export returns an authorized project blob. |
| extension | POST scoped multipart data to /integrations/{name}/{action} within the project. Return a file or reviewed response. |
| signOut | POST /auth/logout invalidates the server session. |

The command type normally names its resource. Proposal actions append the proposal id and operation. Extraction uses /standups/{source}/extract. Subsequent requirement revisions use /requirements/{requirement}/versions. Dependencies are task fields and trace links travel with records. Calendar, risks, memory and report previews derive from the authorized snapshot. For large or restricted projects, add paginated queries and scoped retrieval before sending content to the client. Never ship the entire database and rely on client filtering.

The UI uses readable task keys, artifact keys and source@revision references. Map those keys to project-scoped UUIDs server-side or introduce a DTO mapper. Empty form strings mean unset and estimates may be null. Project dates use YYYY-MM-DD, observation times are UTC ISO strings and agenda times are local. The browser uses display labels for task and proposal states. Convert these to the SPEC enums at the boundary.

## Enforcement and failure behavior

Use secure session cookies, CSRF verification and server authorization before all reads and writes. Derive actor and approval identity from session. Validate resource, patch, source span, scope, dates, role, expiry, current capacity and assignment consent. Hash the exact immutable revision on the server. Recheck under transaction lock, persist execution keys and audit, and publish through an outbox. Never trust client approval, cost, hashes or current state. Mock random revision tokens only simulate equality checks.

The HTTP client includes credentials, X-CSRF-Token and Idempotency-Key on commands. Each explicit submission creates a key. A job response starts polling the project's /runs/{job} at 1.5 second intervals up to 30 times. Return completed, failed or unknown, or an in-progress state. Completion reloads the snapshot. There is no automatic write retry. Reconcile uncertain results before resubmitting. The UI displays errors for 401, 403, 404, 409 and 422. Refresh a stale project before changing it. Implement durable reconciliation and key reuse across uncertain retries on the server and client before production.

## Optional capability boundary

All optional features default off. Settings renders Capability entries from the server. Use the exact names in features/extensions.tsx. Only advertise available after authorization, adapter checks, consent policy and milestone approval. The owner can request enable or disconnect for the listed scope. Never silently migrate Plane authority. Enforce read-only GitHub scopes and repository binding outside the browser.

Transcription and import accept a multipart file and explicit consent. Return JSON with segments containing speaker, start, end and text. Preserve original languages. Review edits before saving a new source. Export returns a blob. Use text/calendar for ICS. Capture, meeting and calendar actions receive explicit input and consent. Digest requests carry consent. Hosted work needs separate redaction, provider and budget enforcement. Staging, deletions, revocation, pause on disconnect and retention enforcement are backend responsibilities. Configure-only entries provide no external implementation. No live recording, third-party email, autonomous release or paid inference occurs here.

## Contract 0.2 additions

- GET /auth/login starts a server-controlled redirect. Return to /workspace after authentication. GET /auth may supply pending invitation summaries, including for a user with no projects. respond sends POST /auth/invitations/{invite} with a boolean accept and expects JSON with an optional project ID. Bind invitations to the authenticated recipient. Owner access codes in snapshots are opaque management IDs. Never expose redemption secrets. Demo acceptance under Team capacity is simulated.
- deleteRecording sends POST /projects/{project}/recordings/{recording}/purge and expects 204. Return authorized recordings with expiry in Project.recordings. Deleting a recording and purging a transcript are distinct operations. Transcription timestamps should be strings in HH:MM:SS or MM:SS, with null for missing values.
- Server snapshots may include usage (monthly spent in INR, daily calls and tokens), jobs, connections and notes. Include arrays even if empty where required. Observer responses must redact everything beyond approved reports, audit summaries and minimum navigation data. Return an active membership matching me. The client rejects mismatched projects and missing active membership.
- New commands cover invitation management, allocation batches, lead questions, exceptions, reconciliation and retry. The simulation command is rejected by the HTTP adapter and excluded from OpenAPI. Recovery is project scoped. The UI expects display status names in jobs and lowercase transport status during job polling.
- Evidence includes commit, run, criterion, optional test version, checklist item (check) and reviewer. Reject incomplete evidence server-side. Use only complete, linked evidence from authorized sources for live verification. Obtain GitHub events via server ingestion, never an untrusted browser replay.
- Replanning guards bind predecessor IDs to an expected revision and date. Recalculate scheduling, feasibility, current status and version checks on the server at approval and application. Return explicit unknowns. The local preview uses a simple priority-first allocation, not a solver.
- The command form retains the last uncertain key in memory for identical retries until refresh. It blocks a different payload pending refresh. Network timeout is 20 seconds per regular request and 90 seconds per multipart extension request. Preserve server-side deduplication across reloads. Refresh and reconcile before repeating a non-command operation.
- P2 uses server-advertised forms with configured scopes. No extension binaries, external bots or provider credentials are bundled. Do not enable an integration solely because its form renders. Validate consent, actor, project, provider policy, budget and file contents before processing.
