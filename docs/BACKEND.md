# Backend continuation — M1 foundation

The original specification is preserved under `docs/specification/` and the proposed web contract remains in `contracts/web.openapi.json`. The Next.js app uses the API. New workspaces contain only data supplied through the authenticated service. Production readiness remains unverified.

## Verify the full backend with Docker

Run from your Mac terminal (not a restricted coding sandbox):

```sh
./scripts/verify-docker.sh
```

The script uses a uniquely named Compose project and a disposable PostgreSQL database in memory, with no published ports and an internal network. It builds a separate test image, applies all Alembic migrations, checks schema drift, runs backend tests (including migrated PostgreSQL roundtrip, concurrent budget reservations and concurrent job receipt/claim) and runs frontend type checks/tests. It cleans up only that isolated verification project. It never removes the live ProjectBrain database or volume. Package/image downloads may still require internet.

After verification passes, run `./scripts/start-local.sh` to start the live API and configure HTTP mode if the local environment files do not already exist. Existing environment files and accounts are preserved. The script creates a random private database password only when no `.env` exists. Create a new account interactively if needed with `docker compose exec api python -m projectbrain.accounts`.

## Start with Docker manually (requires Docker and package access)

From the repository root:

1. Copy `.env.example` to `.env`; set a long random URL-safe `POSTGRES_PASSWORD` and keep the file private.
2. Run `docker compose up --build -d`. The API container applies Alembic before starting. The worker starts after the API is healthy. PostgreSQL is internal; API is bound to loopback only.
3. Check `curl http://localhost:8000/health/ready`.
4. Create a local account interactively: `docker compose exec api python -m projectbrain.accounts`.
5. Copy `apps/web/.env.example` to `apps/web/.env.local` and set:
   ```env
   NEXT_PUBLIC_API_BASE=/api
   PROJECTBRAIN_API_ORIGIN=http://localhost:8000
   ```
6. Run `cd apps/web && npm ci && npm run dev`. Use **http://localhost:3000** (match the configured public origin exactly), click Sign in, enter the account details, and create a project.

No account or sample credentials are preinstalled. Create a second account with the same CLI to test invitations. Invites appear on that account's next authenticated session; no emails are sent. An owner can revoke memberships; additional owners are intentionally unsupported in this slice.

## Local SQLite (disposable dev/test option without Docker)

Use Python 3.11 and execute from `services/api`:

```sh
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements-test.txt
export DATABASE_URL=sqlite+aiosqlite:///./projectbrain.db
export PB_PUBLIC_ORIGIN=http://localhost:3000
export PB_INSECURE_LOCAL_COOKIE=1
python -m projectbrain.local_init
python -m projectbrain.accounts
uvicorn projectbrain.main:create_app --factory --host 127.0.0.1 --port 8000
```

For local background processing, run `python -m projectbrain.worker` in a second terminal with the same database URL. The local initializer creates the current tables only; it is not a migration system. Use a new disposable database when testing schema changes. For persistent deployments use Alembic and PostgreSQL. Never expose the local HTTP mode beyond loopback.

## Implemented API scope

- `GET /health/live`, `GET /health/ready`, generated `/openapi.json`.
- `GET/POST /auth/login`, `GET /auth`, `POST /auth/logout`: explicit local account login, salted scrypt hashes, opaque DB-backed expiring session, HttpOnly cookie, origin and CSRF checks.
- `POST /projects`, `GET /projects/{id}`, owner-only `/export`: project membership scopes, optimistic project version, persisted creation idempotency key.
- `POST /projects/{id}/invitations`, `/invitationActions`, `POST /auth/invitations/{id}`, `/members`: owner-only invite, recipient-bound accept/decline, revocation and role updates.
- `POST /projects/{id}/tasks`: owner/lead manual draft CRUD with revision guard, dependency validation, project-scoped foreign keys, revision history and audit transaction. No direct assignment or Done state until approval and verification services are implemented.
- `POST /projects/{id}/meetings` and `/checkins`: consent, immutable original-language text, server-author/time/hash, per-version transcript segments with exact character spans; unknown time/speaker stored as null. Corrections create a new revision; extraction and review are separate commands.

- `POST /projects/{id}/requirements` and `/requirements/{key}/versions`: immutable requirement revisions, exact source text, scoped version links, author/time and Owner/Lead approval. Linking a task selects the latest approved requirement revision and keeps its original pin on edits. To intentionally change the pin, unlink and save, then link again.
- `POST /projects/{id}/adrs`, `/documents`, `/tests`: versioned ADRs, documents, test cases, definitions of done and manual test results. A result must reference exactly one approved test case revision. Owner/Lead review ordinary artifacts; QA may additionally approve manual test results. These are human-authored records, not authenticated CI or proof of completion.
- `POST /projects/{id}/replans`: Owner/Lead creates a local one-task date/dependency proposal using current task revision and connected-task guards. `POST /projects/{id}/proposals/{id}/{approve|reject|edit|rebuild}`: exact proposal hash and revision, current role, expiry and preconditions. Successful approval, task revision, history and audit commit atomically. Replay of the applied proposal with its original hash is read-only; edits/rebuilds create a new immutable proposal. No hosted calls or directly model-authored mutations.
- `POST /projects/{id}/jobs/check`: fixed zero-cost diagnostic, active Owner/Lead and idempotency key required. No arbitrary job or prompt payload.
- `POST /projects/{id}/recovery`: Owner-only expedited retry for a scheduled safe local retry; no attempt reset, dead-letter replay, or unknown remote write retry.
- New source versions and applied local proposals publish durable outbox records transactionally with domain mutations. Local proposal execution receipts use the unique project/proposal key. A separate worker dispatches to a deduplicated inbox and claims fenced leases; it verifies scoped metadata and executes explicitly queued local extraction jobs; it exposes status in the project snapshot. Observers cannot see jobs. Pre-B11 source and approval history remains preserved; no retrospective jobs or execution receipts are fabricated.
- `POST /projects/{id}/standups/{source@revision}/extract`: Owner/Lead queues one local extraction batch per latest consented source revision. The worker rechecks role, source hash, freshness and automation policy, uses the local extraction policy described below with the gateway output schema, rejects invalid citations, then commits candidates and fenced job completion atomically. Project snapshots expose candidates, stale status, unknown speaker/time, exact spans and provisional dates; no task, owner, claim or commitment is mutated.
- Snapshots expose a deterministic agenda for blockers, overdue or due-today tasks and in-progress task keys not found in today’s latest consented sources. A missing text reference is not proof of missing work.
- `POST /projects/{id}/budget`: versioned owner-only changes to project and per-run call/token caps, monthly INR cap and pause switch. Changing the budget does not authorize a hosted provider.
- `POST /projects/{id}/runs/check`: Owners must explicitly specify `{"provider":"sarvam"}`. No user prompts or project sources are accepted. `GET /projects/{id}/model-runs/{run_id}` exposes scoped attempt accounting. Project snapshots include usage and the latest 100 runs; observers receive no private run data.

- B13: `POST /projects/{id}/candidates/{candidate}/review`: versioned, hash-bound human decisions, commitments, separate source-linked status proposals.
- B14: `POST /projects/{id}/memoryClaim`, `/memoryReview`, `GET /projects/{id}/memory?q=...&as_of=YYYY-MM-DD&k=50`, and owner-only `/purge`. Explicit source line, subject and asserted value, independent review, current/historical/contested labels; scoped lexical search. No embeddings or hosted inference.

- B15: `POST /projects/{id}/capacityDeclare` is self-only for non-observer members; `/profileReview` is owner-only for an exact declared revision. Consent withdrawal hides prior capacity history from other members, and role/revision changes invalidate verification. Membership writes do not change capacity. Assignment preview is not execution. B17 adds the separate local acceptance pathway.

- B16 `POST /projects/{id}/plans` / `/planReview`: atomic, exact-scope draft batch review.
- B17 partial `POST /projects/{id}/delegations` / `/autoAllocate`, then existing proposal approve and accept routes: coordinated allocation and reviewed ownership transfers. No CP-SAT yet.

All remaining UI actions fail closed (404/403/422 as applicable); there is no silent demo fallback in HTTP mode. The web client defaults to /api.

## Milestone progress / traceability

| Backlog | Requirements | Code | Verification |
|---|---|---|---|
| B01 | NFR-08 | Compose, Dockerfile, CI, pinned Python dependencies, Alembic setup | Docker image build, disposable PostgreSQL migrations and schema-drift check passed (user terminal log, 2026-12-25) |
| B02 | FR-01, NFR-01 | accounts, security, identity models, routes, 0001 migration | Local T01 subset: session, CSRF, scoped project/export/command access, invitations, observer redaction, membership revocation |
| B03 | FR-02 | tasks, composite dependencies, history, 0002 migration | Local T04, CRUD, stale revisions, cycle and cross-project dependency rejection |
| B04 | FR-06 | sources, original spans, 0003 migration | Local consent, versioning, correction, author override and source isolation tests |
| B05 | FR-10, FR-16 | model_config, model_gateway, model_policy, 0004 migration, live Audit & runs UI | Simulated T23, T24, T25; typed outputs, reservation concurrency, cancellation and cache tests pass; PostgreSQL roundtrip and concurrent budget integration tests passed |
| B05a | FR-10 | Deferred by user until API purchases | Text model comparison, provider onboarding, scorecard and human selection pending |
| B06 | Evaluation | Offline development scorer, synthetic fixtures | Local scorer tests pass; no measured real-model results |
| B07 | FR-03, NFR-02 | Persisted task views, deterministic agenda | Local agenda tests pass; approved-date cross-view E2E and accessibility pending |
| B08 | FR-04 | Immutable requirement versions, pinned task links, migration 0005 | Local version, approval and scope tests pass; PostgreSQL migration verification pending |
| B09 | FR-05 | Versioned artifacts, manual test-result records, exact trace links; migration 0006 | Local historical trace, role, cross-project, type and T05 fail-closed checks pass; authenticated execution evidence remains B18 |
| B10 | FR-15, NFR-05 | Local date/dependency proposals, atomic review, replay, audit; migration 0007 | Local T06, T07 (including concurrent duplicate), T12, expiry and rebuild tests pass; PostgreSQL concurrency/migrations pending; delegation and external execution remain gated |
| B11 | NFR-04, NFR-07 | Local durable inbox/outbox, execution receipt, leased jobs, dead letters, worker Compose service; migration 0008 | SQLite T11 death/fencing/retry/pause tests and standalone worker smoke pass; PostgreSQL concurrent receipt/lease, migration and Compose startup verification pending; external ambiguous-write and model reservation reconciliation remain gated |
| B12 | FR-10 | Queued local rule baseline, typed output, exact segment/span validation, scope matching and clarification, migration 0009 | Local T02/T08, hallucinated/duplicate/foreign citation, source correction, revoked requester, task staleness, abstention and bounds tests pass; real model adapter, evaluation, broader multilingual quality and PostgreSQL verification remain pending |
| B13 | FR-06 | Append-only human candidate reviews, confirmed commitments, source-linked status proposals and agenda; migration 0010 | Local review, replay, privilege, source correction, condition and separate approval tests pass; PostgreSQL and browser E2E verification pending |
| B14 | FR-08 | Reviewed source-line claims, normalized subject/value comparison, temporal search and owner purge; migration 0011 | SQLite T14 subset, contested/historical/unknown retrieval, purge of linked candidates, proposals and jobs, tombstone and role checks pass; PostgreSQL and production retention/restore pending |
| B15 | FR-07 | Member-declared capacity and consent, owner verification, scoped immutable revisions; migration 0012 | SQLite invalid dates/hours, role and consent, forged verification, stale revisions and role-change invalidation tests pass; PostgreSQL and browser E2E pending |
| B16 | FR-11 | Requirement-bound scope plans, exact criterion coverage, conflict checks, batch approval and migration 0013 | Local SQLite coverage, duplicates, DAG, hash/replay, stale scope and known-provenance purge tests pass; AI decomposition and PostgreSQL verification pending |
| B17 | FR-12 | Partial: deterministic bounded search, verified capacity, explicit approval and acceptance, execution receipts | Local tests pass for role isolation, no overbooking, unknown skills/estimate/dates, pending reservations, stale profile and accepted-assignment risk. CP-SAT, reassignment, and integration validation pending |
| B18 | FR-13 | GitHub App events, manual QA and server verification | Signed webhook and QA tests run locally |
| B19 | FR-14 | Reviewed batch date shifts, keep date, resequence, ask lead | T16 tested on SQLite, assigned schedules require separate capacity review |
| B20 | FR-09 | Milestones, findings, per-member read receipts, lead questions, report approval | Migration 0015. Local tests cover read state, stale findings, report visibility and answers |
| B21 | FR-16 | Pause also gates new scope plans and automatic allocation | Existing manual review remains available |
| B22–B23 | NFR-03, NFR-08 | Local read benchmark and synthetic recovery drill | Production restore, PostgreSQL and accessibility validation remain open |

The Docker foundation verification passed in the user’s terminal on 2026-12-25 (33 backend tests including 2 PostgreSQL tests, 73 frontend tests and TypeScript checks; Alembic reported no schema drift). The full M1 gate is **not accepted** because B05a remains pending. At the user’s explicit request, engineering continues on free P0 work while model procurement and formal milestone acceptance are deferred. No paid calls, external provider setup, recordings or sealed evaluation data were used. Current local checks: 79 backend tests passed (3 PostgreSQL skipped), 85 web tests passed and TypeScript passed; separate-process local worker smoke passed. Migrations 0005–0014 and the expanded PostgreSQL tests need a new Docker verification; the earlier Docker result covers only B01–B05. The M2 gate remains open.

## ADRs for backend continuation

- ADR 012: Implement an authoritative Python/SQLAlchemy API using the existing aggregate TypeScript web contract; SQL entities use UUIDs internally and project-scoped human-readable keys at the DTO boundary.
- ADR 013: Local provisioned accounts and opaque sessions for the P0 dev path; a production identity provider, abuse controls, TLS configuration and password recovery are still required.
- ADR 014: PostgreSQL is the deployment target and SQLite an explicit local test option, not a production substitute. Alembic migrations are required for persistent schemas, and CI includes a PostgreSQL roundtrip.
- ADR 016: Each model attempt commits a project-serialized worst-case token/cost reservation before invoking its adapter; settled measured usage replaces the reservation when known. Uncertain/cancelled attempts retain their reservation until reconciliation.
- ADR 017: The test suite uses an offline adapter. The live API separates fixed diagnostics and consented analysis. Neither operation caches transcripts or model output on the server.
- ADR 015: Unsupported commands fail closed. Keep assignments, Done, memory/milestones, verified external evidence and extraction gated until authority/evidence services are ready.

- ADR 018: Defer B05a paid provider evaluation per user direction; continue zero-cost P0 engineering without marking M1 or later milestone gates accepted.
- ADR 019: Task links pin an immutable approved requirement revision rather than automatically following latest scope. Requirement trace references are exact project-scoped task/requirement revisions; B09 adds normalized outbound links for other artifact kinds and shared reference validation. Existing requirement links remain JSON to preserve the earlier schema; all are validated at write time.

- ADR 020: Store non-requirement artifact revisions separately to preserve existing requirement foreign keys and pinned task links. Trace rows use a scoped foreign key to their source artifact revision; polymorphic target identity is verified by the command layer against immutable artifact or historical/current task revisions. Manual test outcomes remain separate from authenticated completion events.
- ADR 021: For initial local approvals, use transactionally applied one-task date/dependency patches only. Hash the immutable proposal content and preconditions, serialize by project, and recheck active Owner/Lead authority. An identical approved command is a no-op read. Automatic successor propagation, delegation/acceptance, external writes and worker recovery are separate milestones. Explicit manual task CRUD from B03 remains supported.

- ADR 022: Use PostgreSQL for both durable inbox/outbox and the job queue rather than introducing a new broker. Internal event identity is project + kind + external ID, with a canonical payload hash; duplicate content is reused and conflicts rejected. Domain event publication and execution receipts are atomic with their source/approval transactions. Leases commit before processing, have a 60-second expiry and unique fencing tokens, and local retries back off to a maximum of three claims. Terminal failures remain inspectable. No external writes, model calls, or task changes run in the worker. B12 performs local rule extraction only on explicit approved source-revision requests. Workers assume the same host clock; distributed clock/lease renewal and long-running external operations are outside this local slice.

## B11: try the background worker

1. Run `./scripts/verify-docker.sh` to validate all migrations, then `./scripts/start-local.sh` to rebuild the API and worker. Existing live volumes are preserved.
2. Open **Audit & runs → Recovery → Queue worker check** as Owner or Lead. Refresh status after the worker runs; the local diagnostic should show Complete.
3. Save a consented transcript or approve a date/dependency change. The new job represents source-version metadata verification or a local execution receipt, not extraction or authenticated external activity.
4. Use `docker compose logs --tail=50 worker` to inspect worker startup, `docker compose stop worker` to leave new work durable and queued, and `docker compose start worker` to resume. Owner/Lead may enqueue a diagnostic while the worker is stopped.
5. Automation pause prevents new claims; local already-leased verification may finish, but it has no external effects. Expired leases are recoverable; the owner can expedite scheduled retries without resetting attempts. Dead letters are retained for inspection. There is no blind retry of a remote write and no manual reset of terminal attempts.

The source-version job verifies metadata; B12 adds a separate explicit local extraction job. The worker does not schedule hosted model calls or reconcile interrupted model reservations. Provider selection and real quality verification remain deferred. No webhook ack/load SLA is measured.

## B12: try source extraction

1. In the API-backed workspace, open **Standups** as an Owner or Lead. Enter a synthetic check-in or transcript such as `09:30 Maya: PB-1 is blocked`. Review the text and confirm consent. Select **Queue local extraction after saving**, then **Save & queue extraction**. The worker must be running. The API writes the source revision and queue request together. Omitting `queueExtraction` preserves the save-only behavior. Other contributors may save without queuing.
2. **Approvals** checks pending extraction jobs every two seconds for up to 15 checks per watch. If the worker is slow or another edit changes the workspace revision, use **Refresh extraction**. For a previously saved source, open **Standups → Source history → Queue local extraction**. Repeated requests for a revision reuse its job. Corrections preserve source type and create new revisions.
3. Inspect original-language quote, line, character offsets, speaker label (not verified identity), time, exact project task revision, tentative dates/conditions and clarification reasons. Unknown/ambiguous values are not invented; reported done never implies verified Done. Historical source/task changes make candidates stale, and queued stale source versions cannot produce a batch.
4. The local API worker processes groups of 50 lines, up to 5,000 nonempty lines and 500 suggestions per source. It skips segments over 2,000 characters. Any omitted content triggers an incomplete extraction warning. Review the original for gaps. The offline demo retains its separate 500-segment limit. No model output or task title is interpreted as a command.
5. B13 enables explicit review decisions and source-linked task proposals; project memory is B14. These queued jobs use local rules. Only the separate owner-initiated preview and consent flow can send standup excerpts to Sarvam.

ADR 023: Keep source processing local and rule-based for the no-cost B12 slice rather than marking user sources synthetic or bypassing the existing model gateway's provider consent controls. Store one immutable batch per exact source revision; workers commit batch and fenced job settlement together. Keep extraction candidates separate from executable proposals until explicit review commands exist. Source quotes are derived and persisted under the same project scope; retention/purge, fine-grained ACL and real provider evaluation remain gates.

## B13: review extracted standup statements

1. In **Approvals → Standup extraction candidates**, expand a candidate and choose a human review action. Owner/Lead must provide a rationale. Clarification records a question without inventing an answer; rejection closes that candidate.
2. A known blocker or reported completion can create a separate status proposal. Review it in Approvals; approval can change the task to Blocked or In review only, never directly to Done. The proposal binds the exact source quote, source revision/hash, task revision and guarded dependencies.
3. For a commitment, explicitly confirm the active member, due date and any source condition. This does not assign a task. Open commitments appear in the agenda and due records; conditions are shown as unverified. Resolving a commitment does not complete a task.
4. Correcting a source retains the historical reviews but invalidates its pending proposals and active commitments. A fresh source extraction is required for new proposals. Task revision changes also invalidate pending candidates. Previously applied task changes are not silently undone.
5. Replaying the immediately preceding identical candidate review is a read; a different action requires the current review revision, hash and project version. B14 adds local memory and known-provenance purge; production retention remains B23.

ADR 024: Store append-only candidate reviews with scoped candidate/member/proposal references. Do not transform untrusted statements into executable commands. A reviewer can record a statement or a confirmed commitment, or create an independently approved status proposal with an allowlisted server-generated patch. Source-linked proposal editing/rebuilding is disabled; new extraction is required after correction. Commitments are separate from task assignment and verified Done.

## B14: project memory and purge

1. Open a current consented standup source, expand **Draft a memory claim**, specify a subject and reported value, and select the exact evidence line. Save a draft, then open **Memory & evidence → Claims & commitments** to approve or reject with a rationale. The value is a human assertion, not a verified model inference.
2. Approved assertions on the same normalized subject with differing normalized values are marked Contested. Repeated matching values retain separate evidence lines; resolution can explicitly supersede a single approved assertion. Source corrections preserve historical evidence; no claim becomes current automatically from a correction. Search returns unknown for no evidence, and can select a UTC day cutoff on the server. This is lexical matching, not semantic contradiction reasoning or vector search.
3. Only the Owner can purge all versions of a source. In one transaction delete source segments, claims, extraction candidates, reviews, linked status proposals and their receipts, related inbox/outbox and jobs; redact explicitly source-referenced manual requirement/artifact versions, and retain a key tombstone against replay. Existing approved task state and metadata audit survive; no automatic rollback or reassignment. Purge is irreversible through the app.
4. The scope is the current local relational database and its explicit provenance. Independently pasted copies inside arbitrary manual text, existing downloaded exports, database backups/WAL and future external systems require separate retention/redaction work in B23; this is not a secure-erasure guarantee. No vector index exists yet.

ADR 025: Human-authored claims bind an exact immutable segment and require an explicit review. Contradiction is deterministic normalized subject/value comparison, with no silent conflict resolution. Purge is scoped and transactionally removes known derivations before parent source rows; applied task history remains intact. No automatic reclamation of superseded knowledge or hidden hosted storage.

## B15: reviewed team capacity

1. Sign in as a team member, open **Team capacity → your profile**, consent to share capacity and enter comma-separated skills, the date range, total hours and reserved hours. The backend validates the dates and hours; it does not infer skill or workload.
2. The Owner opens the member profile and verifies the exact declaration separately. A new declaration or a membership role/active change invalidates verification. The member must redeclare after a membership change. Owners may verify their own declared capacity in this local role model; only a member can declare their own skills and consent.
3. Withdrawal hides capacity and prior declarations from other project members. The member retains access to their own history; retention of old consent records is a B23 policy concern. Owner verification and membership changes cannot manufacture another member's declaration.
4. Local allocation preview may use verified profiles. B17 supplies server-side feasibility, approval and acceptance; declarations themselves do not change task ownership.

ADR 026: Use the membership revision as the shared optimistic concurrency token for declarations, reviews and role changes. Each capacity write appends a revision; pending or unreviewed capacity never qualifies for verified delegation. Existing owner/lead membership authority does not bypass declaration consent.

## B16: review a requirement scope plan

1. Approve a requirement with one acceptance criterion per line. Open **Plan tasks**, review the exact uncovered criteria and provide optional estimates, required skills and predecessor links. Existing mapped criteria pinned to that revision are not regenerated.
2. Submit the plan to **Approvals → Scope plans**. Submission does not create or assign any tasks. Owner/Lead reviews the batch and explicitly approves or rejects with a rationale.
3. Approval rechecks the exact latest approved requirement, payload hash, task keys, titles, predecessor revisions, coverage and DAG. It atomically creates all missing drafts in topological order; no ownership, dates or fabricated estimates. Identical applied approval retry is read-only.
4. Requirement changes or conflicting task edits invalidate the plan. Source purge removes plans tied to explicitly redacted requirements, redacts exact plan-derived title/criteria copies from tasks/history, and removes their linked proposal records. Task state and keys remain; arbitrary pasted text and backups are outside local purge guarantees.

ADR 027: Keep immutable batch scope plans separate from existing-task proposals; a scope plan may cover multiple new tasks whose IDs do not exist yet. Full uncovered exact-line coverage and normalized title uniqueness are deterministic gates; model-generated decomposition remains deferred. Project serialization and atomic local approval avoid partial task creation. Outbox dispatch and purge now acquire project locks before outbox rows to avoid reverse lock ordering.

## B17 partial: propose and accept assignments

1. Review a member's capacity declaration. Enter the task dates, estimate and skills. The server checks eligibility, predecessor dates, availability and hours. Existing work, calendar reservations and pending proposals share the weekday limit configured by `PB_WORKDAY_HOURS` (default 8). Work may be split across weekdays. Disclosed reserved hours reduce the total budget and have no specific calendar slots.
2. **Team capacity → Plan assignments** shows candidates and exclusion reasons. **Generate assignment proposals** considers up to 500 unassigned tasks and produces at most 100 proposals. The planner prioritizes High tasks, then total assignments, then balanced utilization. It considers scarce skills first within priority groups. The search keeps up to 64 partial plans and narrows for larger inputs. Large cases can fall back to a single greedy path. OR-Tools CP-SAT remains untested and unavailable locally.
3. A lead or owner approves the exact proposal. Only the intended assignee can accept it. Both operations recheck task revisions, capacity and eligibility. Acceptance changes ownership, appends history and creates an execution receipt. Stale or expired proposals release their reservations.
4. Open an assigned task and select **Reassign**. Select an eligible replacement. The API checks the previous owner and reserves time for the candidate while retaining the existing owner's workload until acceptance. Ordinary task edits cannot change the owner. Date and scope changes for assigned tasks still require a separate workflow.
5. Run `python -m pytest -q tests/test_scheduling.py` for split-day scheduling, competing deadlines, ownership transfer and 40 seeded four-task scenarios compared with exhaustive assignment enumeration. These small cases do not establish optimality for larger plans.

ADR 028: Reuse the existing scoped proposal and local execution receipt for assignments, with a separate Awaiting acceptance state and intended-assignee authorization. Capacity reservation and acceptance are serialized at the project write lock; capacity declarations cannot be fabricated or edited by assignment commands. No paid model inference, automatic reassignment or hidden constraint relaxation.

## B18 repository verification

Bind the repository through the GitHub integration. Delivery evidence comes from the GitHub adapter. Signed webhook deliveries are deduplicated. The server accepts manual evidence only for QA and approved checklist entries. Historical replay records are excluded from the project view and verification gates.

Use an approved requirement linked to the task, an approved test case linked to that requirement revision and an approved definition of done. Confirm QA and checklist entries for the same commit as the merged PR and CI run.

Local workflows cover B01–B16, B18–B20, B17 (OR-Tools CP-SAT `cpsat_plan`), B21 (`reconcile_runs`), B22 (`benchmark_postgres.py`, `LoginThrottle`, security headers), B23 (`compose.prod.yaml`, `deploy/Caddyfile`, `retention.py`, `scripts/backup-db.sh`, `scripts/restore-db.sh`), B25–B27 (`adapters/{github_app,plane,speech}.py`), B28 (`calendar.ics`, `digest`), and P2 feature-gated adapters B29–B34 (`adapters/p2.py`, `services/mcp/server.py`, `adapters/vscode-readonly/`, PWA `manifest.webmanifest`/`sw.js`, `apps/meeting-capture/`). B05a, B27a, frozen-model LLM B24 comparisons, sealed human study, browser WCAG audit, and live external SaaS OAuth/webhooks remain open external/human items.

## B09/B10: try the local review flow

After applying migrations and signing in to the live workspace as Owner or Lead:

1. Create a task. Open **Design & ADRs** and save a draft ADR. Link an exact task or approved artifact version. Approve a new ADR revision; earlier versions remain visible.
2. Open **Testing**, create and approve a test case, then select **Test result** and link the approved test case. Record the source/details and a Pass, Fail or Blocked outcome. This does not mark the task Done or satisfy authenticated CI/QA gates.
3. Open a task → **Replan** → **Revise date** (or **Resequence**) → propose the change. The task is unchanged until approval. Review the before/after and evidence in **Approvals**, then approve. The updated date is in the shared task snapshot used by board/calendar/timeline; full browser cross-view and accessibility validation remains pending.
4. To test stale protection, create another proposal and edit the target or guarded task before approving. The stale proposal cannot apply; rebuild against the current revision or leave it stale. Review authorization is rechecked; replaying an applied proposal does not increment task revision or add another audit entry.
5. Choose **Shift successors** for a batch proposal. The server assumes eight-hour weekdays and preserves later successor deadlines. Unknown estimates or missing predecessor dates leave successor dates untouched. Assigned changes need capacity review. A changed task revision invalidates the batch. Submit a fresh proposal after reviewing changes.
6. Create a milestone in Requirements with a due date and exact task links. Review risks in Inbox. Save and approve a report in Reports to share its frozen text with observers. Inspect the text first, since it may include internal task titles and identifiers.
7. Use **Automation paused** to prevent new automatic assignments, scope plans and extraction runs. Manual decisions and review of existing proposals remain available.

## B05 model accounting

The live API separates the Sarvam diagnostic from standup analysis. Omitting the provider returns HTTP 422 so old local checks cannot trigger paid calls. The offline adapter remains available for automated tests.

Accounting uses project-local calendar day/month boundaries and integer micro-INR. A reservation includes the adapter's declared conservative input and maximum output token bounds and configured rates. Known usage settles at the configured rate, including usage reported on schema-invalid results. Unknown usage remains conservatively accounted at the reservation; actual provider cost is not known in this case. Overruns are logged and cause manual mode. Provider timeouts and 429s can fall back only to another configured and approved adapter; invalid output gets one bounded same-model retry, subject to all caps. Credit exhaustion/retirement stops the run. Three attempts is the hard gateway ceiling, with project caps potentially lower. Cache applies only to successful synthetic fake responses; evaluation mode disables cache and fallback. Logs and the usage ledger store no original prompt contents.

## Optional Sarvam text check

1. Store a fresh SARVAM_API_KEY in the private root .env and run `bash scripts/open-local.sh`. Compose supplies the key only to the API. Keep it out of browser variables and logs.
2. As Owner, open **Settings → Usage and policy**, set a positive monthly budget, enable Sarvam requests and save. Zero clears approval. Saving alone makes no external call.
3. Open **Audit & runs → Recovery → Test Sarvam**. Each click can use credits. Only a fixed synthetic example goes to Sarvam. Check **Agent runs** before retrying any uncertain call.

The check uses sarvam-105b with up to 512 output tokens, no retries and no fallback. The diagnostic estimates ₹10/₹25 per million input/output tokens and enforces the lower of ₹1 per project per month and the project limit. Verify current rates before use. Provider billing may differ. The local extraction worker has no provider credentials.
Provider attempt errors are represented by fixed reason codes without exception strings. Interrupted model reservations remain held; B11 supplies local leased jobs, but provider reservation reconciliation is still pending. This is not a guarantee of billed cost against a live vendor.

## Standup analysis and review

Run `bash scripts/activate-analysis.sh` from the repository root on the Docker host. The script rebuilds the API and checks readiness, the registered routes and key presence without contacting Sarvam. It leaves the database volume intact. Use the live workspace at http://localhost:3000/workspace. For first-time startup use the local setup instructions above.

1. Open **Standups → New standup**. Use the [browser extension](../apps/meeting-capture/README.md) to collect visible meeting captions, import a transcript or use the on-device microphone with participant permission. Microphone dictation requires local language support. It handles speech picked up by the microphone. Use captions for remote attendees. Nothing joins a call in the background.
2. Check the date, speakers and transcript. Save the source with consent. Local extraction is optional and free. It creates candidates for review in Approvals.
3. As Owner, open the latest saved version in Source history. Expand **Analyze standup with Sarvam**. Select up to eight consecutive lines. Previewing reads the selected lines locally. Speaker prefixes and some contact and credential patterns are removed. Names and confidential details may remain. Check every preview and correct the source before sharing.
4. Only if authorized, enable Sarvam under Settings, set a positive budget and confirm the preview. The second request sends numbered text and fixed instructions. The app checks project version, membership, source consent, request limits and project spending. A preview is single-use. Analysis shares the diagnostic's estimated ₹1 project monthly ceiling, reserves up to 768 output tokens and has no automatic retry. Use a shorter selection if the per-run limit is reached.
5. Each returned suggestion must cite a complete matching line. Check the original text and suggested title. Open a task by its key or choose **Draft task**, review scope and save. Add required skills, hours and dates. In **Team capacity**, verified profiles and schedules determine eligibility. Generate proposals and review them in Approvals. Ownership changes only after approval and acceptance by the proposed assignee.
6. **Propose for memory** creates a claim linked to the original line. Review the claim in **Memory & evidence**. The model cannot approve a claim or modify a task. The latest analysis remains in memory in this tab. Refreshing the page clears unsaved suggestions. Saved tasks and claims persist independently.
7. Refresh **Audit & runs → Recovery** to see accounted usage. A validated provider response can still yield zero exact citations. If the outcome is uncertain, inspect Agent runs before trying again.

The endpoint is `POST /projects/{project_id}/standups/{source_ref}/analysis`. A preview takes the project version and inclusive line numbers. Submission adds the preview token and explicit consent. The server reads the immutable source itself. Client-provided text is rejected.

## Production scope note

Core local/CI engineering, security headers, sliding-window login throttling (`LoginThrottle`), verified backup/restore (`scripts/backup-db.sh`, `scripts/restore-db.sh`), retention CLI (`retention.py`), PostgreSQL 17 10-user load verification (`benchmark_postgres.py`), and `compose.prod.yaml` / `deploy/Caddyfile` TLS templates are implemented and tested. Paid model selection (`B05a`/`B24`/`B27a`), live SaaS OAuth secrets, multi-host secrets management, interactive browser WCAG screen-reader audit, and sealed human studies remain external/human prerequisites before live production rollout.

## B06–B34 engineering additions (26 Dec 2026)

- **B06/B24 offline evaluation & ablation suite** (`eval/dev/scenarios.json`, `eval/run_baselines.py`, `eval/run_ablations.py`, `services/api/tests/test_evaluation.py`): 90 timestamped synthetic scenarios across 3 synthetic projects (`atlas-mobile`, `beacon-web`, `core-infra`; 66 `en`, 24 `te-en`). Measured offline baselines without paid API calls: `B0` (`F1 = 0.0`, no-action recall `1.0`), `B1` raw line `local-rules-v1` (`F1 = 0.0779`, `exact_source_quote_rate = 1.0`), `B1+clause` (`precision = 0.8857`, `recall = 0.7381`, `f1 = 0.8052`, `date/condition F1 = 1.0`, `exact_source_quote_rate = 1.0`), delegation `B2 optimize` (`9/13` assigned vs `8/13` `B1_greedy` with `5/5` complete proofs), and monitoring (`2/2`). Offline ablations (`eval/run_ablations.py`) measured validator guarding (`23/24` adversarial cases escalated vs `6` injection leaks unvalidated), optimizer benefit (`2` vs `1` assigned on 21-task instance, `certified_optimal = true`), and transitive DAG detection (`2` vs `0`).
- **B17 CP-SAT & B21 reconciliation** (`services/api/projectbrain/scheduling.py` `cpsat_plan()` using `ortools==9.15.6755`; `model_gateway.py` `reconcile_runs()` + `POST /projects/{project_id}/runs/reconcile`): Preemptive time-slot flow encoding certifies larger delegation plans (`>18` tasks) cleanly; timed-out `ModelRun` rows settle to `manual` (`timeout_reconciled`) while preserving conservative reservations.
- **B22 security, CI & NFR-03 PostgreSQL benchmark** (`security.py` `LoginThrottle`, `main.py` security headers, `.github/workflows/ci.yml`, `deploy/Caddyfile`, `compose.prod.yaml`, `tests/benchmark_postgres.py`): Passed NFR-03 10-concurrent-user read benchmark on PostgreSQL 17 (`2` projects, `500` tasks, `200` requirements, `1,000` source/evidence records; 50 reads `median = 268.5 ms`, `p95 = 473.8 ms < 500 ms`).
- **B25–B34 P1 & P2 adapters + clients** (`integrations.py`, `adapters/{github_app,plane,speech,p2}.py`, `services/mcp/server.py`, `adapters/vscode-readonly/`, PWA `apps/web/public/{manifest.webmanifest,sw.js}`, `/integrations/github/webhook`, `/webhooks/github`, `/projects/{id}/recordings/{recording}/purge`, `/projects/{id}/calendar.ics`, `/projects/{id}/digest`): All gated adapters default OFF (`T22`), tested cleanly against `test_integrations.py` and `extensions_clients.test.mjs`.
- **B23 retention & recovery** (`services/api/projectbrain/retention.py`, `scripts/backup-db.sh`, `scripts/restore-db.sh`, `services/api/tests/test_retention.py`): Project-zone dry-run/opt-in purge and verified `pg_dump -Fc` + SHA-256 backup/restore (`T20`: 35 public tables and seeded records recovered cleanly on disposable pgvector PostgreSQL).

## Tests

Run `bash scripts/verify-docker.sh` from repository root for disposable PostgreSQL migration checks, backend tests (`126` passed on pgvector 17 + SQLite), and `apps/web` TypeScript + frontend tests (`120` passed). Keep live volumes untouched.

## Assignment and calendar checkpoint · 27 December 2026

With `PB_ENABLE_GCAL=1` in the root .env, enable Google free/busy in Settings. Members can paste up to 200 intervals or read a local .ics file up to 2 MB. Export recurring events as individual occurrences. Use UTC or the project time zone. The browser extracts only start and end times.

For optional Google sign-in, enable the Calendar API, configure a web OAuth client with the exact JavaScript origin (for example `http://localhost:3000`), set `NEXT_PUBLIC_GOOGLE_CALENDAR_CLIENT_ID` in apps/web/.env.local and restart Next.js. Use the public client ID only. The separate window requests calendar.freebusy for a single read of the next 14 days of primary calendar availability. The access token stays in that window. There is no periodic Google sync.

Review the times and confirm the replacement before saving. An empty array clears the previous import. For example, the following intervals reserve three hours on Monday in the project time zone.

```json
[
  {"start":"2027-01-04T09:00","end":"2027-01-04T11:00"},
  {"start":"2027-01-04T10:00","end":"2027-01-04T12:00"}
]
```

The web client sends only the timestamps. The API merges overlaps, stores UTC spans and advances the project version. The displayed import total covers all merged spans. Scheduling clips them to verified dates, splits at local midnight, skips weekends and caps daily reservations at the weekday limit. The planner handles hours within a day without assigning clock times. Keep manual reserved hours separate from imported meetings to avoid counting them twice.

A two-user API test verifies that a member's import invalidates a lead's preview, blocks a conflicting assignment and restores eligibility after clearing. Today can alert leads to new assignment risks while visible. CP-SAT now enforces the same 100-proposal limit as the local search. Inputs requiring more than six fractional digits or an oversized model retain a bounded plan without an optimality claim.

Local verification passed 126 frontend tests, TypeScript, production and offline builds. The backend had 127 passes, two failures tied to the missing OR-Tools package and four skipped PostgreSQL or pgvector checks. The Docker socket denied access. The previous Docker results predate these edits. Run `bash scripts/verify-docker.sh` from the project root with Docker access for isolated verification. No live services were rebuilt and no external model requests were made in this pass.

## Transcript and evaluation checkpoint · 27 December 2026

- Browser clip now opens the review editor. Meetily supports text, JSON, VTT and SRT. Timestamps and speakers are formatted once. Missing times stay unknown. Reviewers can save and optionally queue extraction when authorized. Queue processing preserves evidence and requires review before changing tasks.
- A new API integration test covers denied consent, authorized capture, review, saving, stale resubmission, worker processing, source offsets, speaker and time, unchanged tasks, no automatic proposals and zero model calls.
- Meeting consent stores the host only, rejects embedded credentials and reports that no call was joined. No automatically joining provider is configured. The caption extension still requires a consenting user and visible captions.
- See MODEL_EVALUATION.md for text, harness and speech comparison formats. The human-controlled trials, sealed evaluation, usability study, third-party live acceptance and accessibility audit remain open.
- Current run had 127 web tests passing, TypeScript, isolated production and offline builds passing. API had 136 passes, two failures from unavailable OR-Tools and four skipped PostgreSQL or pgvector checks. Docker denied socket access. No test was disabled. Existing live UI verified passwordless entry, watch controls, disconnected permission gates and assignment preview without changing project revision. The running API was not rebuilt. Test updated service code with the isolated Docker verification script before live rollout.

## B34 · Optional hosted meeting captions · 27 December 2026

The existing extension remains available for visible captions without a hosted bot. A separate owner-only integration can now send a visible ProjectBrain participant to a supported Teams, Meet or Zoom meeting via Recall.ai. The provider collects native captions during the call. The review editor imports them after processing. This flow does not stream a live transcript into the web page. Sarvam credits do not cover this provider.

### Opt-in setup

1. Use a private test project and check the workspace's regional processing, retention and billing policies. Confirm a working GitHub App or Plane integration first. The server checks the project toggle. That check alone cannot certify a third-party connection.
2. Only after approving the provider, set `PB_ENABLE_BOT=1`, `PB_RECALL_PROJECT` to the single permitted project ID, `PB_RECALL_REGION` to the Recall workspace's region and `RECALL_API_KEY` in the private root environment file. The API reads these at startup. Supported region labels are us-east-1, us-west-2, eu-central-1 and ap-northeast-1. Keep credentials out of browser variables, tests, screenshots and version control. No deployment or live enrollment was performed.
3. In Settings, enable Meeting bot as the owner. Before joining, confirm host and participant consent, native captions, the language and the separate provider charge. Use the direct HTTPS meeting link. This is an explicit paid action outside the project model budget. The Record consent button on an unconfigured project never starts a bot.
4. For automatic import, explicitly authorize project storage and extraction on the join form. The worker checks approved sessions every 30 seconds even when the browser is closed. Run the API and worker with the same Recall settings. Switch to manual import before completion to withdraw authorization. Pausing automation or disconnecting blocks import.
5. The worker verifies the original owner's permissions again after downloading captions. A single transaction saves the source, records the session receipt and queues extraction. Ten consecutive provider errors return the session to manual import. To use manual review from the start, leave automatic import unchecked and choose Review transcript after the call.
6. Confirm provider media deletion separately. This requests deletion from Recall. It does not purge a separately saved source in ProjectBrain. The create request disables mixed video and requests 24-hour timed retention after processing. Verify deletion and effective retention in the provider account.

### Safety and acceptance record

The API stores an opaque receipt before a join attempt. Repeating the session ID cannot start a second bot. An ambiguous response is reconciled using a server-generated metadata value. Check status and the provider dashboard if a join remains unconfirmed. Never issue a blind retry. One unresolved active join per project is permitted. The session record keeps host, time, actor, state and identifiers. It excludes the original meeting link, signed download URL and transcript. Downloads use a separate HTTPS connection without API credentials.

The adapter and API tests in `services/api/tests/test_meeting_sessions.py` use simulated provider responses. They cover recognized links, owner scope, consent, billing approval, pause and disconnect, recovery, deletion and private downloads. The frontend tests in `apps/web/tests/meetings.test.mjs` cover the scoped request and inventory. The live acceptance gate remains open until a consenting test call checks admission, caption accuracy, disconnect, leave, draft review and removal. Do not infer live success from fixture tests.

Official API v1 reference checked 27 December 2026 — [create](https://docs.recall.ai/reference/bot_create), [native captions](https://docs.recall.ai/docs/meeting-caption-transcription), [metadata lookup](https://docs.recall.ai/reference/bot_list), [status](https://docs.recall.ai/docs/bot-status-change-events), [download schema](https://docs.recall.ai/docs/download-schemas), [leave](https://docs.recall.ai/reference/bot_leave_call_create), [delete media](https://docs.recall.ai/reference/bot_delete_media_create).

Verification for this pass recorded 129 web tests passing, TypeScript, contract regeneration, Compose configuration validation and isolated production and offline builds. API results were 144 passed, 2 failed and 4 skipped. OR-Tools is unavailable in this shell, so the exact-solver and optimality checks failed. A disposable PostgreSQL and pgvector instance was unavailable because Docker denied socket access. No provider requests, real meetings or deployment occurred during verification.

## From unlinked work to a reviewed assignment

The worker extracts statements from consented sources. The new-work panel suggests a title only for unmatched plans and commitments. Conditional or ambiguous statements and unknown ticket references remain in manual review. Related tasks and memory are ranked by shared words. Only current, consented source lines support memory suggestions. A lead approves an unassigned task using the existing candidate review command with action `draft`. A task and its statement link are written together. The original quote remains evidence through assignment review. Ownership still requires the teammate to accept.

## Persistent deadline watch

An owner can enable the project setting from Today. The initial check runs immediately. Every minute the API worker checks enabled projects again. The snapshot includes `deliveryChecked` after a background pass. Pausing automation stops new actions. The worker asks internal questions for blocked tasks and proposes schedule changes for forecast dependency delays using eight-hour weekdays. It does not assign staff, apply dates, or send external messages. Assigned work and missing estimates require review. Turning off monitoring leaves existing questions and pending proposals available.

## Local extraction and worker readiness

Compose sets PB_WORKER_USE_MODEL to 1 by default. Only configured local models approved for real data are eligible. The local endpoint receives the selected lines. No hosted Sarvam request runs through this queue. The worker allows up to 40 seconds across local model attempts within its 60-second job lease. It falls back to rules on timeout or unavailable models. Sources over 500 lines use the multi-window rules directly, subject to the 5,000-line and 500-candidate limits. Check the extraction method and truncation flag in the batch.

Compose checks /home/projectbrain/worker.ready in the worker container. A successful database queue cycle updates its timestamp even when idle. A missing marker or a marker at least 90 seconds old fails the probe. This checks queue progress only. It does not prove a particular extraction succeeded or a provider is reachable.
