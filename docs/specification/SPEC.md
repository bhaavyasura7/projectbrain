# ProjectBrain: Full Specification (SRS and design)

## 1. Product

An AI project coordination harness for small software teams (3 to 10 members). It ingests authorised standups and events, keeps versioned project state and memory, proposes tasks, assignments and replans, checks evidence, and executes approved actions. Humans stay accountable.

Loop: initiate → requirements → plan → delegate → standup → monitor → replan → approve → execute → report.

**Research questions**
- RQ1: Does transcript-to-action with project memory reduce coordination effort against manual and rules-only work?
- RQ2: Does constrained delegation and graph-based replanning improve action validity over an LLM-only planner using the same model?
- RQ3: Do event-driven execution and evidence checks limit cost, duplicate actions and unauthorised changes without losing usefulness?

**Never build:** employee ranking or performance inference, private message surveillance, implicit availability inference, autonomous merge or deploy, automatic external emails or invites, credential delegation, arbitrary web or computer operation, hidden recording, payroll or HR decisions.

## 2. Roles and authority

| Action | Owner | Lead | Developer | QA | Observer |
|---|---|---|---|---|---|
| Manage members, policy, integrations, retention, kill switch | yes | no | no | no | no |
| View project | yes | yes | yes | yes | approved reports and audit summaries |
| Edit requirements, ADR drafts | yes | yes | draft | draft | no |
| Approve scope, dates, milestones, release | yes | yes | no | no | no |
| Propose or approve assignment | yes | yes | accept own | accept own | no |
| Confirm progress on own task | yes | yes | yes | yes | no |
| Record test result | yes | yes | no | yes | no |

The agent cannot grant permissions or approve its own proposals. A new assignment needs lead approval **and** assignee acceptance.

**Autonomy**
- Automatic: receipt, deduplication, indexing, derived risk flags, internal agenda and report drafts, reminders for accepted commitments.
- Approval required: task creation or status change, assignment, date change, scope or architecture change, new commitment.
- Forbidden: everything in "Never build", and access policy changes by the agent.

## 3. Functional requirements

| ID | P | Requirement | Acceptance condition |
|---|---|---|---|
| FR-01 | P0 | Projects, users, invitations, roles | Project A member cannot reach project B objects, sources, jobs or exports |
| FR-02 | P0 | Task CRUD, labels, dates, owner, status, revision, dependencies | Persists; cycles rejected; history recorded |
| FR-03 | P0 | Board, calendar, timeline, agenda | Approved date change shows in all views; keyboard accessible |
| FR-04 | P0 | Versioned requirements and acceptance criteria | Approved revision keeps history and exact source |
| FR-05 | P0 | ADRs, test cases and results, traceability links, documents | Verified links persist; old versions queryable |
| FR-06 | P0 | Transcript upload or paste, structured check-in | Source version, speaker and time or `unknown`; correctable |
| FR-07 | P0 | Declared skills and availability | Only reviewed profiles; capacity revisions and consent kept |
| FR-08 | P0 | Project memory query and correction | Current, historical and contested evidence shown; missing gives `unknown` |
| FR-09 | P0 | Notification inbox and report | Duplicate reminders suppressed; stale and unknown labelled |
| FR-10 | P0 | Extract decisions, commitments, done and planned work, blockers | Candidates cite a source span; ambiguity goes to review |
| FR-11 | P0 | Plan tasks from approved requirements | Drafts have criteria, estimate or `unknown`, dependencies, scope evidence |
| FR-12 | P0 | Constraint-based delegation | Candidate meets skill, availability, capacity; infeasible stays unassigned |
| FR-13 | P0 | Observe events, verify linked evidence | Failed, stale or unlinked check never implies completion |
| FR-14 | P0 | Dependency impact and replanning | Verified downstream path, alternatives and assumptions shown; no silent edits |
| FR-15 | P0 | Proposal approval and execution | Exact revision, role and preconditions; duplicates applied once |
| FR-16 | P0 | Run history, explanations, budget caps | Consequential proposals have source and state refs or abstain; exhaustion goes to manual mode |
| FR-17 | P1 | Plane task adapter, live GitHub App | Contract and isolation tests pass; disconnect pauses sync |
| FR-18 | P1 | Audio transcription, local or approved hosted | Editable text, timestamps, uncertain speakers, deletion |
| FR-19 | P2 | Meetily, Khoj, calendar, IDE, browser, MCP, PWA, live meeting bot | Capability gate, minimal scopes, adapter tests; core unchanged |

Also P1: richer ICS export, notification digest, release checklist, retrieval source viewer.

## 4. Non-functional requirements

| ID | Target | Verification |
|---|---|---|
| NFR-01 | No cross-project read or write | Negative tests on API, retrieval, workers, caches, exports, proposals |
| NFR-02 | Responsive, keyboard navigable, labelled, visible focus | Accessibility scan and walkthrough |
| NFR-03 | p95 normal read < 500 ms, 10 concurrent users | Benchmark on documented data and device |
| NFR-04 | Durable event receipt, webhook ack < 2 s when healthy | Signature, redelivery, queue outage tests |
| NFR-05 | No direct model mutations; evidence required | Schema validation, command allowlist, approvals |
| NFR-06 | Budget and call caps; tokens, latency, retries measured | Forced exhaustion test |
| NFR-07 | Safe retries, stale invalidation, recovery | Concurrency, worker death, ambiguous write tests |
| NFR-08 | Repeatable deploy, retention, purge, backup and restore | Fresh install, restore, purge tests |

Load profile: 2 to 3 projects, 500 tasks, 200 requirements, 1,000 source or event records. No production SLA claim.

## 5. Architecture and stack

- **Web:** Next.js, TypeScript, Tailwind, dnd-kit, FullCalendar core, simple Gantt and graph views.
- **API:** FastAPI, Pydantic, SQLAlchemy, Alembic. Sessions, project RBAC, domain commands, audit.
- **Database:** PostgreSQL, optional pgvector.
- **Worker:** typed Python state machine with PostgreSQL inbox, outbox and leased jobs. Add LangGraph, Redis or Celery only after a measured need recorded in an ADR. No Kafka, graph database or microservices.
- **Solver:** greedy, then OR-Tools CP-SAT for coordinated constraints.
- **Models:** configurable candidates behind one gateway, set in `config/models.yaml`: Sarvam 105B, Qwen, DeepSeek and GLM for text; Saaras v4 and local Whisper for speech. Fake and local providers keep P0 free of paid APIs. See `docs/MODELS.md`.
- **Ops:** Docker Compose, HTTPS proxy, pytest, Vitest, Playwright, GitHub Actions, structured logs.

Layout: `apps/web`, `services/api`, `services/worker`, `adapters/`, `contracts/`, `tests/`, `eval/`, `docs/`.

## 6. Data model

Every project-owned row has `project_id`, with composite foreign keys so edges cannot cross projects. Ids are UUIDs, times UTC, unknown values null. Sources and their versions are immutable.

| Group | Entities and key fields |
|---|---|
| Identity | Workspace; Project(task_mode, timezone); User; Membership(role, status); Invitation |
| Capacity | MemberProfile(skills, verified_by); Availability(hours, reserved, range, revision, consent) |
| Work | Task(key, title, criteria, labels, skills, estimate, priority, state, dates, owner, revision, adapter_key); Dependency(pred, succ, verified); Milestone |
| Artifacts | Requirement, RequirementVersion(criteria, status); ADR(alternatives, version); Document; TestCase; TestResult(commit, run, outcome); DefinitionOfDone(version, rules) |
| Sources | Meeting(consent); SourceVersion(hash, ACL, retention); TranscriptSegment(speaker, start, end, text) |
| Memory | MemoryClaim(subject, value, source span, valid_from, valid_to, observed_at, status, supersedes); Commitment(owner, date, condition, status); TraceEdge(from, to, type, state: verified, proposed, stale) |
| Harness | Event(source, external_id, hash, correlation_id); Job(attempts, lease, state); AgentRun(model, prompt_version, tokens, latency); Candidate; Proposal(patch, evidence_ids, preconditions, hash, expiry, revision); Approval; Execution(idempotency_key, outcome); Outbox |
| Records | Audit (append-only); Notification(dedupe_key); Report(snapshot); RiskFinding(revision); Budget |

Normalised event: `{event_id, project_id, kind, source_version_id, external_id, observed_at, effective_at, payload_hash, actor_id, correlation_id}`

Candidate: `{kind, target_task_id, owner_id, claimed_status, due_date, condition, source_segment_id, source_span, ambiguity, confidence_label}`. Confidence is not a probability unless measured.

Task states: `draft`, `backlog`, `in_progress`, `in_review`, `blocked`, `done`.

## 7. Harness lifecycle

receive → normalise → extract → retrieve → plan and validate → review → approve → recheck → execute → observe → audit and reconcile

- Verify schema, signature and project; hash, deduplicate and persist before processing.
- Extract only new or changed facts, with project-scoped context.
- Invalid or ambiguous results create a clarification, not a guess.
- Per event revision: at most 2 extraction attempts, 1 escalation, 1 proposal batch. Bounded tool reads and timeouts, dead-letter queue, manual recovery.
- The scheduler checks only open commitments and time rules. No periodic model polling.

**Proposal states:** `pending`, `needs_clarification`, `awaiting_acceptance`, `applying`, `applied`, `failed`, `unknown`, `rejected`, `stale`, `expired`, `superseded`. Edits create new revisions.

**Apply (local):** one transaction: lock proposal and affected rows; return the stored result if already applied; verify role, project, approval hash, expected revisions, capacity and required acceptance; apply only allowlisted fields; write audit, execution (unique key) and outbox together.

**Apply (remote):** serialise per target; read current state; compare revision or hash; send allowlisted fields; verify. On ambiguous timeout record `unknown` and reconcile before any retry. Do not claim exactly-once remote effects.

## 8. Workflows

### 8.1 Standup
Record consent, then accept audio, transcript or check-in. Split by speaker and topic. Supply candidate task ids and a project glossary. Match exact ids first, then scoped text or vector shortlist. Before the meeting, build a deterministic agenda (accepted commitments, blockers, deadlines, missing updates). After it, group proposed changes, decisions and reminders.

Validation: quote exists in the cited segment; task, owner and date are valid in this project; relative dates resolve from meeting date and timezone; hedged statements stay tentative; unknown speaker or cross-repository PR number goes to clarification.

### 8.2 Memory
Types: episodic (sources, events, history), semantic (requirements, facts, skills), prospective (commitments, conditions), procedural (playbooks, definition of done), derived (risks, reports, with input snapshot). Same claim adds evidence; a new one is a candidate; a contradiction is `contested`. Only authorised approval supersedes. Filter by project, ACL, validity and status before ranking. Purging a source invalidates its claims, proposals and indexes.

### 8.3 Planning
Input: approved requirement version, criteria, milestone, ADR links, capacity, estimates, dependencies. Decompose into drafts with sources. Check ids, cycles, duplicates and coverage gaps. Topological schedule for known durations. Lead reviews scope; assignment and dates are approved separately. On a requirement change, compare versions and follow verified edges; report direct and transitive impact; keep old versions and rejected alternatives.

### 8.4 Delegation
Binary `x[t,m]`. It is 0 if membership, authorisation or a verified skill is missing. Assigned hours ≤ declared remaining hours. Unknown estimate means no automatic allocation. Predecessors constrain start. Objective, in order: assign eligible high-priority work, minimise unassigned tasks, minimise changes to the plan, balance disclosed capacity. Show eligibility reasons and alternatives. An availability change makes proposals stale.

### 8.5 Verification
| Evidence | Establishes |
|---|---|
| Standup statement | reported progress only |
| Commit or open PR | activity |
| Merged PR | change merged |
| CI check | that check's result at that commit |
| QA result or review | criterion verified for that requirement version |

`done` needs every item in the versioned definition of done, or an approved exception.

Risks: overdue and not verified done; blocked (verified or confirmed, else labelled unconfirmed); stale accepted commitment; milestone where earliest finish exceeds target or durations are unknown. Alert only on new or materially changed findings. Reports state counts, source ids, unresolved gates, assumptions, last sync and unknowns. The model may phrase stored facts but not invent percentages or "on track".

### 8.6 Replanning
Trigger on requirement change, delay, confirmed blocker, capacity change or failed linked CI. Traverse verified edges, reject cycles, compute earliest start = max(predecessor finish, readiness) and finish = start + duration in working time. Missing duration gives `unknown`. Offer a bounded set: keep date, resequence, revise date, or ask the lead. Show the comparison with the original.

## 9. API

Project routes are under `/projects/{id}`:
`/members`, `/invitations`, `/profiles`, `/availability`, `/tasks`, `/dependencies`, `/milestones`, `/requirements`, `/requirements/{id}/versions`, `/adrs`, `/documents`, `/tests`, `/trace`, `/meetings`, `/checkins`, `/standups/{id}/extract`, `/memory`, `/plans`, `/delegations`, `/replans`, `/proposals` (`/{pid}/approve|accept|reject|edit|rebuild`), `/calendar`, `/evidence`, `/risks`, `/reports`, `/notifications`, `/runs`, `/audit`, `/budget`, `/integrations`, `/export`, `/purge`.
Global: `/auth`, `/projects`, `/integrations/github/webhook`.

Publish OpenAPI. Errors: 401, 403 or 404 applied consistently, 409 stale, 422 schema. Job status by polling or SSE.

## 10. Adapters

| Adapter | Contract and fallback |
|---|---|
| TaskStore | list, get, createDraft, applyPatch, links. Local SQL (P0), Plane REST (P1). One authority per project; no two-way sync. Outage marks mirror stale and pauses writes. Migration to local is explicit, with fresh approvals |
| Plane MCP (P2) | read-only; use REST if incompatible |
| GitHub | P0 fixture replay; P1 App with read-only issues, PRs, checks; verify HMAC on raw payload and delivery id; explicit repo mapping |
| Transcription | `transcribe(audio)` → timestamped segments; Saaras v4 (batch) or local Whisper; original-language text is the evidence; Meetily import P2 |
| Memory search | `search(project, query, time, k)`; text and pgvector; Khoj P2 only after isolation, citation and purge tests |
| Calendar | internal P0; ICS P1; Google free/busy opt-in P2 |
| Model gateway | typed output, fake provider, token accounting |
| Extensions (P2) | browser clip of explicit text or URL; read-only VS Code view; installable PWA; scoped read-only MCP; live meeting bot only with consent and a validated integration |

## 11. Screens

Today, Standups (upload, review), Board, Calendar, Timeline, Requirements, Design/ADRs, Testing/Release, Team Capacity, Memory/Evidence, Approvals, Audit/Agent Runs, Settings.
Approval shows before and after, evidence, required role, conflicts, approve, reject, edit. Timeline shows verified arrows and candidate changes; unknown estimates display as unknown. Release readiness reports gate status only; release is authorised by a human outside the system.

## 12. Security, privacy, cost

Server-side membership checks before any query or retrieval. Treat transcripts, repository text and tool output as data; restricted tool list; no secrets in prompts. Secure sessions or OIDC, CSRF protection, size limits, encrypted secrets and backups, token revocation, kill switch. Consent, retention, purge and speaker correction for audio and text. Local processing preferred; hosted transfer is opt-in with redaction.

Set per-run and per-project call and token limits. Cache by content, model and prompt version. No model calls for arithmetic, permissions or scheduling. Paid use only after explicit approval (set in rupees as `monthly_inr`; the original design proposed $5). On exhaustion, queue or switch to manual mode.
