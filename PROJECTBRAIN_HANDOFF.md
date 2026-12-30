# ProjectBrain handoff · 30 December 2026

## Current checkpoint · Pre-project market research

Requirements → Market research uses browser requests to public GitHub repository search and Hacker News comments via Algolia. An optional DEV tag loads article descriptions by tag alone. Only search terms are submitted. Select one to four results and review the document, including the public URLs. Keep the “Market research · ” title prefix to list it in this panel. All saved documents remain in Design & ADRs → Document. Local keyword suggestions are hypotheses for interviews and experiments. Review approval enables the existing owner-only Sarvam preview with a 900-character evidence window. Users can turn a quoted answer into a linked draft requirement. Nothing is approved or sent to a model automatically.

Verified live discovery using generic public terms (eight results per provider), workspace bundle delivery, type checks, production build and 147 web tests. Live document submission and paid Sarvam synthesis were not exercised. No new dependencies or API changes. Prior backend activation status remains unconfirmed.

## Previous checkpoint · Calendar availability, assignment proposals and daily Inbox summary

Run `bash scripts/activate-analysis.sh` from the repository root to rebuild the API and worker on the existing database. This session could reach the HTTP readiness endpoint but lacked Docker socket access. The running containers still need activation. The new controls appear when the API reports the new settings.

- In Today → Deadline watch, an owner can enable background checks, opt into assignment proposals and schedule a daily Inbox summary by project hour. Existing projects retain their previous behavior until configured. The worker uses deterministic capacity rules. It proposes up to five unambiguous matches per check, reserves pending hours and respects calendar conflicts. Approval and teammate acceptance are required. Rejected assignments stay closed for the same task revision.
- See docs/BACKEND.md for Settings → Google free/busy. Import a local .ics file or configure Google OAuth for an on-demand 14-day preview. Live Google sign-in requires a client ID. Only time intervals reach the backend.
- Caption Capture 0.6.0 is packaged and served locally. Reload the source folder extension or replace an older extracted copy with the new archive and reload. Refresh the tab. A public YouTube watch page with CC supports a 45-second local test. No automatic workspace transfer in this mode. Real YouTube playback, consenting meeting capture and live Google sign-in remain unverified.
- Verified 34 targeted API tests including calendar conflict, rejection, approval and acceptance, 143 frontend tests, contract and type checks, isolated production build, Compose configuration and exact served archive bytes. No live project settings were changed.
- Full host API suite had 166 passes, four PostgreSQL skips and two failures in evaluation and scheduling. The host Python environment lacks OR-Tools, pinned in services/api/requirements.txt. Recheck with bash scripts/verify-docker.sh when Docker is accessible.

## Previous checkpoint · Browser extension 0.5.0 and hosted setup

The running workspace serves /projectbrain-captions.zip. Rebuild after extension changes with `python3 scripts/package-captions.py`. The archive contains only nine allowlisted extension files. In Chrome or Edge, load the unpacked folder and refresh the local workspace. Standups → New standup checks the installed version. Automatic mode checks the destination before capture, waits up to two minutes for a unique visible panel, leaves call controls usable while waiting, and handles expanding caption logs. Press Stop to transfer. Escape cancels. Reload the extension and refresh meeting tabs after updates.

Verified the UI in the in-app browser, the local download against source, the production build and 141 web checks. No real call or hosted join was exercised. The in-app browser cannot load Chrome extensions. A consenting call with native captions in the same Chrome or Edge window as ProjectBrain is needed for live validation.

Settings → Integrations → Hosted meeting setup shows project-specific prerequisites. For tinku the API reports no Recall binding, no enabled GitHub App or Plane connection, and the Meeting bot toggle is off. Keep the Recall key in the private environment. The browser capture path needs none of these. Successful hosted delivery now opens its source in Approvals. No provider call or production data change was made in this pass.

## Earlier checkpoint · Transcript review and local project selection

The in-app browser now reopens tinku after reload. ProjectBrain QA contains synthetic records and was hidden through the local project picker. Its database rows are preserved. Restore from Hidden on this browser. The preference is browser-specific and scoped to the development profile.

Save and queue now opens Approvals for the exact source revision. Source history opens existing results directly. Owners can select a line needing clarification or move through the transcript in chunks and preview each excerpt before authorizing Sarvam. The extraction watcher now covers the worker model window and reports timeouts and competing edits. Verified the existing QA transcript through the live UI, including source selection, local preview and disabled provider submission before consent. No transcript was transmitted to a hosted provider during this check. 140 frontend checks passed. Live meeting capture and hosted joins remain unverified.

## Earlier checkpoint · Live activation verified

The Mac host activation succeeded. No rebuild is needed for this checkpoint. Direct API readiness, frontend proxy readiness and /workspace returned HTTP 200. A fresh passwordless session loaded both existing projects and was closed afterward. The updated routes are present, the retired replay route is absent and the model check accepts Sarvam only. One local diagnostic completed on its first worker attempt. The Docker socket is still restricted to the host.

One Sarvam connectivity check returned complete / validated_output using a fixed prompt without project content. It may have used provider credits. Both existing extraction batches used local rules. One candidate is stale and one needs clarification. No tasks, approvals or transcripts were changed. Deadline watch was off. Hosted meeting joins were unconfigured on the checked project.

Next live validation is a consenting browser meeting using the unpacked extension described below. Check the receipt and the resulting candidates in Approvals. Only send actual meeting content to hosted analysis after consent. Earlier solver and PostgreSQL test gaps are separate from the working live stack.

## Earlier checkpoint · Caption delivery and queue health

Run `bash scripts/activate-analysis.sh` from the repository root in the Mac terminal. Docker Desktop started, but the coding session cannot use the Docker socket. Port 3000 serves the new UI. The API on port 8000 was unreachable at handoff. The passwordless development profile now shows readiness and recovery on /signin. No database reset or hosted model call was performed.

Reload the unpacked apps/meeting-capture extension (0.4.0) and refresh the workspace and meeting tabs before pairing. The popup distinguishes draft receipt, confirmed save and queue, and unconfirmed delivery. Only consented automatic appends refresh the project version before sending, with checks for project, account, role, time zone, automation pause and duplicate source IDs. Check Source history before retrying an ambiguous write. The worker now bounds local model wait time, keeps late lines of long meetings in the rules pipeline and publishes a queue heartbeat for Compose.

Verified 137 web checks, type checking, production build, Compose configuration and 37 targeted backend checks. Live verification still needs Docker activation, a consenting browser call through Approvals and a worker health check. Hosted bot configuration and earlier solver and PostgreSQL verification gaps remain outstanding.

## Earlier checkpoint · New work and background follow-ups

Unlinked, unconditional commitments and plans now appear in Today and Approvals. A lead can review a proposed title, dates and hours alongside related tasks and cited current or contested memory. Match suggestions use shared words. The server checks source revision and permissions, creates one unassigned draft and links it to the original candidate. A confirmed commitment can proceed to assignment approval and separate acceptance. New work, duplicate rejection, purge and a two-member acceptance flow were exercised locally.

Today → Deadline watch → Enable and check now lets an owner authorize project-internal blocker questions and dependency replan proposals. The worker scans enabled projects every minute. The last worker check is shown on refresh. Date changes require approval. No external follow-ups are sent. Review the implementation in work_drafts.py, delivery_agent.py and features/work-drafts.tsx.

Docker Desktop startup timed out and its socket was missing. The local PostgreSQL stack could not be updated. When Docker is running use bash scripts/activate-analysis.sh in the project root to rebuild API and worker on the existing data. Verify the deliveryAgent route, worker timestamp and a consenting meeting. No new hosted provider requests were made. Production web build and 133 frontend checks passed. The full backend run still had the two solver-related failures and four database skips. The final targeted checks passed.

## Earlier checkpoint · Meeting delivery

Standups → New standup now offers consented Save and queue for the Chromium extension. Pair an empty form and press Stop in the extension. Escape cancels. Hosted meetings separately support owner-authorized background import through the worker, with permission rechecks and a single source and extraction receipt. The worker and API both need the Recall configuration. The live call remains unverified. At last check Docker and the API were unavailable on this host and the Recall project, region and key were unset. The extension path needs no Recall subscription. See apps/meeting-capture/README.md and docs/BACKEND.md.

## Earlier checkpoint · API-backed workspaces only

The web app always uses HTTP. The offline HTML build, seeded projects, sample transcripts, role switching, simulated failures, and GitHub replay endpoint were removed. Earlier entries describing these features are historical. Keep isolated data in tests and evaluation only. A new profile has no projects and a new project has one owner and no work records. Approval gates use GitHub adapter evidence and manual QA. Legacy replay events and simulated run records are excluded without deleting historical database rows.

Latest local checks covered 132 web tests, strict unused-local and type checks, the production build and compiled asset scan. Backend results were 153 passed, two failures related to missing OR-Tools and four skipped database tests. The old preview on port 3417 was stopped. The frontend on port 3000 serves the updated landing page. The running API on 8000 still exposes the old replay endpoint because access to the Docker socket was denied. Run `bash scripts/activate-analysis.sh` from the repo root on the Docker host. This rebuilds the API and worker and checks that the replay endpoint is gone. No provider calls were made.

## Standup assignments and earlier verification

Today → Needs your review → Review statement opens the selected statement in Approvals. For an existing unassigned task, a lead can verify a suggested teammate and date, then record the commitment and create a proposal atomically. Previously confirmed commitments can also supply the evidence. Lead approval and assignee acceptance are separate. A corrected source or closed commitment invalidates the proposal and releases capacity.

The API advertises `standupAssignments` to leads. The web client disables combined submission without that flag. See `services/api/tests/test_standup_assignments.py`, `apps/web/tests/standup-assignment.test.mjs` and `apps/web/tests/screens.test.mjs`. Regenerated the web contract.

Verified 27 December with isolated data. Browser review through lead approval passed. A two-user API test covered acceptance. All 134 web tests, type checking, production and offline builds passed. Backend had 151 passes including all seven new cases, two failures in scheduling and evaluation with OR-Tools missing, and four skips requiring disposable PostgreSQL or pgvector.

The running API on port 8000 was older than the checkout. Docker socket access was denied here. From the repo root with Docker available, run `bash scripts/activate-analysis.sh` to rebuild the local API and worker and check routes. Preserve existing volumes. Recheck the solver tests with the pinned dependencies and the database suite on a disposable database. Real meeting capture through transcript ingestion and live Sarvam analysis remain unverified in this pass. No paid requests or deployment were performed.

**Resume here.** The user has explicitly deferred deployment. Continue feature work in the existing workspace. Keep the deployment instructions below for later.

## Full Spec Implementation & Verification Pass (26 Dec 2026)

Completed remaining software engineering, solver, security, load benchmark, integration adapter, client, CI/TLS deployment, evaluation/ablation, and academic SRS/runbook deliverables across `services/api`, `services/mcp`, `adapters/`, `apps/web`, `eval/`, `scripts/`, `deploy/`, `.github/`, `contracts/`, and `docs/`:

- **B06/B24 synthetic evaluation & ablation suite** (`eval/dev/scenarios.json`, `eval/run_baselines.py`, `eval/run_ablations.py`, `services/api/tests/test_evaluation.py`): Added **90** timestamped scenarios across 3 synthetic projects (`atlas-mobile`, `beacon-web`, `core-infra`; `66` `en`, `24` `te-en`). Measured deterministic baselines (`B0` F1 `0.0`, `B1` raw line `0.0779`, `B1+clause` `0.8052`, `exact_source_quote_rate = 1.0`, `B2` optimize `9/13` vs `8/13` greedy, monitoring `2/2`) and offline ablations (`23/24` adversarial validation/escalation vs `6` injection leaks unguarded; CP-SAT optimizer `2` vs `1` on 21 tasks; transitive DAG detection `2` vs `0`).
- **B17 OR-Tools CP-SAT & B21 reconciliation** (`services/api/requirements.txt` `ortools==9.15.6755`, `services/api/projectbrain/scheduling.py` `cpsat_plan()`, `services/api/projectbrain/model_gateway.py` `reconcile_runs()`, `POST /projects/{id}/runs/reconcile`): Certified exact CP-SAT interval-flow delegation on `20+` task packs (`test_scheduling.py`) and conservative timeout-run reconciliation (`test_model_gateway.py`).
- **B22 security, CI, TLS deploy & NFR-03 PostgreSQL benchmark** (`services/api/projectbrain/security.py` `LoginThrottle`, `main.py` headers, `.github/workflows/ci.yml`, `deploy/Caddyfile`, `apps/web/Dockerfile`, `compose.prod.yaml`, `services/api/tests/benchmark_postgres.py`): Passed PostgreSQL 17 10-concurrent-user read benchmark at `SPEC.md` scale (`2` projects, `500` tasks, `200` requirements, `1,000` source/evidence records -> `median = 268.5 ms`, `p95 = 473.8 ms < 500 ms`), plus `test_identity.py` throttling `429` and response header checks.
- **B25–B34 P1/P2 adapters & clients** (`services/api/projectbrain/integrations.py`, `services/api/projectbrain/adapters/{github_app,plane,speech,p2}.py`, `services/mcp/server.py`, `adapters/vscode-readonly/`, `apps/web/public/{manifest.webmanifest,sw.js}`, `services/api/projectbrain/exports.py`, `services/api/projectbrain/routes.py`, `services/api/tests/test_integrations.py`, `apps/web/tests/extensions_clients.test.mjs`): Implemented signed read-only GitHub webhook (`/integrations/github/webhook`, `/webhooks/github`, `T13`), guarded Plane mirror (`T09`, `T21`), consented speech upload/purge (`T10`, `T14`, `T26`), calendar `.ics`/digest (`B28`), feature-gated Meetily/Khoj/Google free-busy/Browser clip/Meeting bot (`T22`), read-only stdio MCP server, read-only VS Code extension, and static-only PWA shell.
- **B23 retention, backup/restore & deliverables** (`services/api/projectbrain/retention.py`, `scripts/backup-db.sh`, `scripts/restore-db.sh`, `docs/deliverables/{SRS_AND_ARCHITECTURE,USER_AND_OPS_GUIDE}.md`, `docs/specification/{ACCEPTANCE,BACKLOG}.md`): Verified `T20` schema-drop PostgreSQL restore drill (`35` tables + seeded row recovered) and `test_retention.py`. Open human/external gates remain `B05a`, `B27a`, frozen-model `B24` runs & human usability study, browser WCAG screen-reader audit, literature review verification, and live external SaaS tokens.

## Frontend UI and landing page update

Completed the dialog, scrollbar, row-highlight, multi-step wizard, and landing-page redesign pass across `apps/web` and rebuilt the standalone `ProjectBrain.html` demo:

- **Wide dialogs, centered sign-in, and themed scrollbars** (`apps/web/app/style.css`, `apps/web/components/ui.tsx`): Widened `<dialog>` (`min(920px, 94vw)`) and `.access > .panel` (`min(100%, 920px)`), centered `main.access` (`margin: 0`), fixed `.access .brand` alignment, and styled `.access details` as inset cards. Moved dialog scrolling into `.dialog-body` with a pinned header (`dialog > .between`) and `overflow: hidden` on `<dialog>` so rounded corners stay intact. Added global light/dark `--scroll` / `--scroll-hover` floating pill scrollbars (`::-webkit-scrollbar*` plus `@supports (-moz-appearance: none)` fallback) and replaced sharp `border-radius: 0` row highlights on `.line`, `.event`, `.gantt`, `.proposal`, `.stats button`, and `.text` with rounded hover pills and fading inset `::before` hairlines.
- **Step-by-step dialog wizards** (`apps/web/components/ui.tsx`, `apps/web/features/work.tsx`, `apps/web/features/records.tsx`, `apps/web/features/sources.tsx`, `apps/web/features/admin.tsx`, `apps/web/features/verification.tsx`, `apps/web/features/workspace.tsx`): Added a reusable `<Stepper>` (`StepItem` progress header, per-step validation, optional `canSubmitAny` quick save when editing) and keyed `<Dialog>` by modal name and record ID. Converted `TaskForm`, `RecordForm` (keeping `"Test result"` outcome and unverified notice on Step 1), `Plan`, `Capture` (`New standup`, `Check-in`, and `Review source` with expanded `<SegmentEditor open />`), and demo `Profile` into multi-step forms using `.step-card`, `.check-list` / `.check-item`, `.gate-grid`, and `.step-summary`.
- **Expanded landing page & atmospheric backgrounds** (`apps/web/features/landing.tsx`, `apps/web/app/landing.css`): Enabled `<Walkthrough />` on `/` (`demo={false}`) alongside demo/offline modes; added `#workflow` (4-step Coordination loop), `#features` spotlight cards (`.mini-gantt` dependency propagation and `.mini-diff` versioned traceability), interactive 5-role `#governance` explorer and fail-closed safeguards, expanded `#faq`, and bottom `.cta-band`. Added section-scoped light/dark radial washes (`--aura-blue`, `--aura-lilac`, `--aura-mint`, `--aura-peach`, `--arc-edge`), mirrored bottom dusk horizon, and frosted translucent cards without adding extra `<FeatureArt>` gradients or breaking the 3 `/workspace` link count.
- **Verification & pending checks:** `cd apps/web && npm run check && npm test && npm run offline` passed (`tsc --noEmit` exit `0`, **118 passed / 0 failed**, `ProjectBrain.html` updated). `next dev --webpack` is running on port `3000` (HTTP `200`, `/api/health/ready` proxy `200`). Automated Chrome DevTools inspection could not connect (`DevToolsActivePort` missing) and `npm run build` was not run alongside the running dev `.next` directory; run an isolated `npm run build` and light/dark visual walkthrough of the multi-step forms and landing page when convenient.

## Standup action plan

Open Approvals → Open. An Owner or Lead sees an action plan for current, consented and exactly task-linked extraction candidates. The source filter also applies to the plan. Review an update, propose the status, then independently review the proposal. After approval, the old candidate is read-only. A matching applied proposal can connect it to the next task revision only when the source, span, quote, task and resulting status agree. Corrections and unrelated later revisions invalidate this link.

The plan shows related memory, downstream dates, current checks, eligible owners and the existing lead conversation. It routes to review, assignment, inbox, schedule or verification. It can prefill a question from the current tab's matching Sarvam result. Opening the plan from analysis can queue local extraction. Local extraction and the hosted model can disagree. Neither automatically applies the model response. Unmatched statements remain in the ordinary review flow.

Live QA verification showed PB-1 with five open checks, a link to the pending inbox question and the applied original statement. No live writes or paid calls. Automated integration exercised worker extraction, approval, a single follow-up, duplicate prevention and a lead response without clearing the task. Key files are apps/web/services/standup-plan.ts, apps/web/features/standup-plan.tsx, apps/web/features/review.tsx, apps/web/tests/standup-plan.test.mjs and services/api/tests/test_candidate_reviews.py.

**Earlier deployment status.** The Mac reconnected. The running QA workspace showed one blocked task with an existing open question. Project brief correctly excluded it from new follow-ups and returned the source after a frontend reload without requiring manual session renewal. Preview question reported the answer route unavailable. Docker socket access was denied. No deployment, live project mutation or paid call was made in this pass.

## Deployment and acceptance

1. From the repository root on the Mac, run `bash scripts/activate-vectors.sh` for the full stack. Requires the existing PostgreSQL 17 service running, Docker and existing web dependencies. It runs the disposable PostgreSQL verification stack, checks a private pg_dump archive under .local-backups, then creates a local compose.override.yaml for the pgvector image, rebuilds the API and worker, and applies scripts/vector.sql. It reuses the existing volume. The backup contains private data. Do not commit or share it. The script has passed shell and Compose configuration checks only. For an API-only rollout keeping the original database image, use the commands below instead.
2. Refresh the workspace. Run a topic search twice. Expect PostgreSQL memory when the vector schema is active, and confirm revision invalidation with the isolated test. Exact task IDs intentionally bypass embedding. The cache stores normalized document vectors with revision, actor, project and digest. The query is never persisted. Set PB_VECTOR_SEARCH=0 on Next to opt out.
3. In the synthetic QA project test Ask Sarvam → Preview question. Verify the displayed records and budget before authorizing one request. Test a follow-up against the same records. The previous question is included. Only answers with exact supporting substrings and in-scope references are displayed. A matching quote does not guarantee the answer is correct. Run the standup test below separately.
4. In a disposable project create a draft and edit it to Blocked. In Project brief, review the editable questions and approve a batch. Verify one project inbox question per selection, one draft report and no duplicates. The planner ranks work and screens pending actions. A person authorizes the write. It does not send external messages.
5. Reload the v0.3.0 Chromium extension. With consent, test automatic caption panel selection, draft transfer and manual fallback in Teams, Meet and Zoom web meetings. The automated test uses simulated page elements and the extension message flow. No real call has been captured.

Main new code lives in services/api/projectbrain/brief_ai.py, vectors.py and routes.py, apps/web/features/brief-answer.tsx and blocker-sweep.tsx, apps/web/services/vector-search.ts and apps/meeting-capture/panels.js. The API routes end in brief/answer, brief/vectors and triage.

**Standup deployment history.** Deploy the tested `standup-lines-v3` correction to the local API. The running backend last served v1. Its preview worked and its first verified live extraction linked PB-1 correctly but classified an explicit blocker as planned work. The new code passed a local replay. It still needs a Docker rebuild and a live retest.

## Project brief checkpoint

Open Intelligence → Project brief as a live Owner or Lead using the Next.js /api proxy. In ProjectBrain QA, try “missing synthetic test data”. The browser returned PB-1, its applied meeting quote, and an existing pending follow-up using local semantic and keyword search. The exact PB-1 lookup skipped Ollama. No messages, writes or paid model calls were needed. Checked the light mobile and dark desktop layouts, restored the original preference, and passed TypeScript, 108 web tests, an isolated production build and an offline build.

- The Next.js handler in apps/web/app/api/brief/route.ts checks origin, session, CSRF, project membership, actor, role and version. It uses the existing API for the project snapshot. Embedding runs on the Next.js host via Ollama on loopback port 11434 with nomic-embed-text in development. Set PB_LOCAL_EMBED=1 on the Next server to opt in outside development.
- apps/web/services/brief.ts ranks tasks, applied blocker quotes, current consented memory and approved records. It uses at most 64 records and the first 1,000 characters per record for embeddings. Larger sets, paused automation, exact task IDs or an unavailable model use keyword search. With the optional database extension, document vectors persist for the current project revision. Evaluate retrieval on larger projects before choosing a permanent index.
- apps/web/features/brief.tsx and apps/web/app/brief.css render the top six results. When a task ranks first, a rules-based planner checks dependencies, blocked work, current checks and open proposals and offers a review action. Search itself is read-only. The separately approved follow-up batch can write to the project. New coverage lives in apps/web/tests/brief.test.mjs. The standalone demo does not include this live-only screen.

## Blocker agent demo

Open Today → Resolve blockers as an Owner or Lead in a live project with blocked tasks. The browser ranks blocked tasks by high-priority work, reachable open dependents and the earliest linked deadline. It looks for exact, current citations and checks the API's eligibility and proposal records. The recommended action changes when a question, reply, conflicting claim or assignment proposal exists.

- Verified on PB-1 in the live QA workspace. It linked the exact standup line, counted five unresolved checks and zero downstream tasks, and suggested asking the lead. No message was posted and no paid request was made during this change.
- After deploying v3, a consented Sarvam analysis may return an editable follow-up question alongside a blocker. Keep the same tab open and go to Today. The matching source line, actor and project are checked before using this draft. If no usable AI question exists the UI uses a local template. The agent triages tasks already marked Blocked. It never changes status from a meeting on its own.
- The optional Watch control rechecks the snapshot every 30 seconds while Today is visible and idle. It does not run a background worker or make paid calls. Inbox posts require a click. Test the post → wait → reply → verify cycle with two test users in a disposable project. Browser verification so far covered the citation and manual recheck only.
- Main files are `apps/web/features/blocker-agent.tsx`, `apps/web/services/blockers.ts`, `apps/web/features/workspace.tsx`, `apps/web/tests/blockers.test.mjs` and `services/api/projectbrain/standup_ai.py`. PostgreSQL memory uses scoped text matches. Project brief adds request-scoped local embeddings. Persistent vector storage and conversational answers now have implementation and tests. Live deployment remains pending.

## Instructions for the next agent

Work in `/Users/likhith/Projects/projectbrain` on Likhith’s Mac. Preserve existing source, private configuration, database, and history. This folder had no Git metadata at handoff. The project files on disk are the working copy. This document alone contains no source code or credentials. Use the same workspace or obtain a private source copy excluding secrets.

The product turns consented meeting notes into evidence-linked tasks, proposed assignments and reviewed project memory. Keep cost low and preserve human approval. Use the existing local profile. Avoid new installations unless authorized. Give the user a short update after each verified milestone.

## First action on a Mac with Docker access

Run these commands in Terminal. The activation script targets the API, checks readiness, the analysis route, provider selection, key presence and blocker handling. It does not call Sarvam.

```bash
cd /Users/likhith/Projects/projectbrain
bash scripts/activate-analysis.sh
docker compose ps
```

Look for **standup-lines-v3 registered** and **Local blocker check passed**. A generic “API ready” message alone may be from the previous build. The previous coding session could edit files and use the browser but Docker socket access was denied. The user or a separate local agent ran Docker commands successfully.

If the existing web server is stopped, run `cd apps/web && npm run dev` from the root. Open [the workspace](http://localhost:3000/workspace). Refresh the workspace after rebuilding. A stale session once produced “Permission denied” until Refresh renewed it. Never delete the live volume or reset accounts to fix a session.

## What was verified

| Area | Evidence and limits |
|---|---|
| Local stack | Next.js dev server running on port 3000 (HTTP `200`, `/api/health/ready` proxy `200`), FastAPI on 8000 (`healthy`), PostgreSQL (`healthy`, Alembic `0015_monitoring` at head on preserved `projectbrain_db` volume), and worker (`Up`, PostgreSQL `SELECT 1` verified). Earlier `bash scripts/activate-analysis.sh` reported `API ready. Standup analysis registered. Sarvam key present. No model calls made.` Note: running `projectbrain-api-1` currently serves `standup-lines-v1`; `standup-lines-v3` and vector changes on disk await the deferred Docker rebuild. |
| Verification & isolated PostgreSQL | `bash scripts/verify-docker.sh` passed **126 backend tests** (Alembic `0015_monitoring` up-to-date, PostgreSQL 17 pgvector + SQLite suites, OR-Tools CP-SAT, P1/P2/MCP integration suites, zero skipped/failed) and **120 frontend tests** + `tsc --noEmit`; `benchmark_postgres.py` passed NFR-03 (`268.5 ms` median, `473.8 ms` p95 on 500 tasks / 10 concurrent users); `eval/run_baselines.py`, `eval/run_ablations.py`, `compose.prod.yaml` validation, and the isolated `T20` restore drill all passed. Chrome DevTools interactive WCAG audit, paid Sarvam `B05a`/`B27a`/`B24` model evaluations, and sealed human user studies remain open human/external items. |
| Sarvam | The server-side sarvam-105b connection test succeeded with 103 tokens. The live frontend uses the API. Mock data remains isolated to offline demos and tests. Existing historical test entries were retained. |
| Live analysis v1 | The QA source preview removed the timestamp and speaker. The successful request used 189 tokens, 503 ms, zero retries. The exact citation and task link passed. Category was wrong. The ledger also showed a separate 159-token invalid run whose cause was not established. |
| Correction and follow-up v3 | Removed the fixed planned example in the model instructions. A local check grounds explicit present-tense blockers in the cited text. Ambiguous statements stay subject to clarification. Regression tests verify the observed case and that the task remains unchanged. No live v3 call yet. |
| Review and delegation | Confirmed with simulated provider output and local API tests. Draft tasks, proposed memory claims, capacity and skill checks, assignment approval and assignee acceptance work together. No live task, memory claim or assignment was saved during this test. |
| Capture | The UI exposed the disabled-until-consent microphone and Receive captions controls. No microphone was activated. The Chromium extension reads a user-selected visible captions panel. Real Teams, Meet and Zoom calls still need testing. |

## Next acceptance check

1. Use the Owner profile in **ProjectBrain QA → Standups → Source history**. Open the existing synthetic source `SU-a60cf595@1`, line 1. Avoid creating duplicate sources.
2. Open **Analyze standup with Sarvam → Preview selected lines**. The free preview should show only “PB-1 is blocked by missing synthetic test data.” Confirm the selected range is 1–1. The original line begins with “09:35 Tester:”.
3. The earlier one-call approval has been used. Obtain permission before another billable test. Confirm the key pasted into an earlier chat was rotated before further use. Never print the key, paste it into a prompt, expose it in client code or share the private environment file.
4. If authorized, submit the synthetic preview once. Expect one **blocker**, the original quote, line 1, **Review PB-1**, and zero rejected citations. Leave the existing task unchanged. A schema-valid response alone does not prove the category is correct.
5. Refresh **Audit & runs → Agent runs**. Confirm v3, request count and token usage. **Recovery** displays the latest Sarvam request and estimated spend. On timeout, check the ledger before retrying. If invalid, reproduce offline with a synthetic response and inspect the schema without storing sensitive provider content.

The project limit was ₹1 per month. The last displayed total was **₹0.006055 of ₹1**, including previous checks and reservations. It is an internal estimate, not the provider balance. Never increase limits silently. The connection test and analysis share the limit.

## Workflow boundaries

- Meeting capture requires consent and a manual start. For browser meetings load `apps/meeting-capture` unpacked in Chromium. Pair with **New standup → Receive captions**. Stop capture, review speakers and text, then save. The extension does not join calls, read native desktop clients or capture meeting audio. Microphone dictation needs on-device recognition and language support.
- Local rule extraction is optional and stays on the server. Sarvam analysis is a separate owner action for up to eight consecutive lines. Review redaction manually. A preview is single-use and bound to the selected revision, user, project and lines. Use shorter excerpts if the token limit is exceeded.
- The latest unsaved analysis lives in the current tab. Reload, project switch or source change can clear it. Save reviewed work separately. A task draft links the source via its label. Memory claims require review. Assignments use verified profiles, skills, dates and available hours, then approval and acceptance. No autonomous task writes.
- Remaining work is limited to human/external dependencies: paid model-quality evaluation (`B05a`/`B24`/`B27a`) and sealed human labeling/usability studies, interactive browser WCAG assistive-technology QA, live third-party SaaS OAuth/webhook tokens (`B25`–`B27`, `B29`–`B34`), academic literature verification, and human viva sign-off. Review [backlog](docs/specification/BACKLOG.md) and [acceptance](docs/specification/ACCEPTANCE.md) before final presentation.

## Cleanup, Wiring & Live Activation Pass (26 Dec 2026)

Resolved all identified hardcoded, stubbed, stale, unwired UI, and unindexed paths while preserving every fail-closed approval, consent, and budget invariant (`T01`–`T26`):

- **Backend configuration, live GitHub gate & optional runtime adapters** (`services/api/projectbrain/{sarvam,config,evidence,main,local_speech,delegation,scheduling,security}.py`, `services/api/projectbrain/adapters/speech.py`): Made Sarvam model, base URL/path, pricing rates, timeout, and diagnostic budget env-configurable (`PB_SARVAM_MODEL`, `SARVAM_LLM_BASE_URL`, `PB_SARVAM_INR_*`, `PB_SARVAM_TIMEOUT`); broadened `Settings.local_enabled` to any loopback HTTP origin; updated `evidence.gates()` so real signed `"GitHub App"` `PR merged` + passing commit `CI` events set `"Live repository verification"` to `True` while preserving `"Signed fixture"` `False`; initialized `github_webhook_secret`, optional `plane_transport`, and optional local Whisper / Sarvam STT `speech_engine` on `app.state` when explicitly provisioned; configurable `PB_WORKDAY_HOURS`; TTL-based `LoginThrottle` eviction.
- **Memory search, retention endpoints, worker maintenance & DB indexes** (`services/api/projectbrain/{memory,routes,worker,extraction,models}.py`, `services/api/migrations/versions/0016_indexes.py`, `compose.yaml`, `.env.example`): Added multi-field tokenized relevance ranking (`search_claims`) on `GET /projects/{id}/memory`; exposed `POST /projects/{id}/retention/preview`, owner-only `POST /projects/{id}/retention/purge`, and `githubRepo` in snapshots; added periodic run reconciliation + optional retention maintenance (`PB_WORKER_MAINTENANCE_SECONDS`, `PB_WORKER_AUTO_PURGE`) in `worker.py` and optional approved local-LLM extraction hook (`PB_WORKER_USE_MODEL=1`) in `extraction.py`; added composite indexes across `audit`, `model_runs`, `memory_claims`, `evidence_events`, and `workspace_records` (`0016_indexes` Alembic head); passed optional integration/worker env flags and `/config` mount cleanly in `compose.yaml`.
- **Frontend configurability & full live endpoint wiring** (`apps/web/{app/api/brief/route.ts,app/local-workspace/route.ts,schema.mjs}`, `apps/web/services/{brief,vector-search,contracts,http}.ts`, `apps/web/features/{admin,operations,extensions,planning,sources,brief,caption-receiver}.tsx`, `contracts/web.openapi.json`): Made embed URL/model/batch limits (`PB_EMBED_URL`, `PB_EMBED_MODEL`, `PB_EMBED_MAX_RECORDS` with 64-doc chunking), local origin, and capture origin configurable; removed stale UI copy in `admin.tsx` / `brief.tsx` / `operations.tsx` and enabled inline historical `memoryClaims` filtering in `sources.tsx`; wired live UI controls for retention preview/purge, stalled model-run reconciliation, backend `.ics` / digest downloads, GitHub repository binding, Plane mirror check/sync/reconciliation, and Khoj scoped search.
- **Verification & live activation:** `bash scripts/verify-docker.sh` passed **127 backend tests** (0 failed, 0 skipped) and **122 frontend tests** (0 failed, 0 skipped) + `tsc --noEmit` + `npm run contracts` + `npm run offline` (`ProjectBrain.html` rebuilt). Rebuilt and activated live `projectbrain-api-1` and `projectbrain-worker-1` via `bash scripts/activate-analysis.sh` (`standup-lines-v3 registered`, Alembic `0016_indexes (head)`, existing `projectbrain_db` data preserved, web `/workspace` `200`, `/api/health/ready` `ready`).

## Full Live Capability, Vector Store & Performance Pass (26 Dec 2026)

Activated local LLM/vector infrastructure, eliminated P2 persistence gaps, and optimized hot PostgreSQL snapshot latency while keeping all fail-closed safety invariants (`T01`–`T26`):

- **Live Ollama routing & fallback fix** (`config/models.yaml`, `services/api/projectbrain/model_config.py`, `services/api/projectbrain/extraction.py`, `compose.yaml`): Added live `config/models.yaml` routing local Ollama `qwen3:8b` -> `nemotron-3.5-bolt:e2b` (`http://host.docker.internal:11434/v1`, `approved_for_real_data: true`, ₹0) plus `sarvam-105b`; fixed empty `PB_MODELS_CONFIG=""` resolution in `load_model_config()`; stripped `<think>`/fence wrappers in `_try_local_model_extract` (verified live `qwen3:8b` extraction returning schema-valid `PB-1` blocker inside API container).
- **Live PostgreSQL `pgvector` & enabled P1/P2 capabilities** (`scripts/activate-vectors.sh`, `compose.override.yaml`, `.env`): Backed up `projectbrain_db` to `.local-backups/`, upgraded `projectbrain-db-1` in place to `pgvector/pgvector:1.0.0-pg17-bookworm` (`vector 1.0.0` + `pb_search.embedding`), refreshed database collation, and enabled P1/P2 integration flags + local `PB_GITHUB_WEBHOOK_SECRET` + `PB_SARVAM_STT_ENABLED=1` in private `.env`.
- **Persisted P2 adapters & Google free/busy capacity deduction** (`services/api/projectbrain/adapters/p2.py`, `services/api/projectbrain/delegation.py`, `services/api/projectbrain/routes.py`): Persisted consented anonymous `Google free/busy` intervals (`WorkspaceRecord(kind="freebusy")`) and subtracted overlapping busy hours in `delegation.context()`; upgraded `khoj_search_project()` to search across tasks, artifacts, memory claims, and local `nomic-embed-text` embeddings; persisted consented `meeting_bot` join queues (`Audit` + `WorkspaceRecord`); guarded unconfigured Plane check/sync calls with explicit `422` configuration errors.
- **Hot snapshot performance (`158.2 ms` median / `383.8 ms` p95):** Sized asyncpg PostgreSQL pool (`15+20` in `db.py`), replaced ORM entity hydration in `LocalTaskStore.list` / `list_sources` with column selects, consolidated `WorkspaceRecord` & `usage_dto` queries, eliminated duplicate `delegation.context` & `O(N^2)` event/requirement scans, and skipped `jsonable_encoder` on `GET /projects/{project_id}`.
- **Verification & open human gates:** `bash scripts/verify-docker.sh` passed **128 backend tests** (`0` failed/skipped) and **122 frontend tests** + `tsc --noEmit` + `npm run contracts` + `npm run offline`; `tests/benchmark_postgres.py` passed (`median = 158.2 ms`, `p95 = 383.8 ms < 500 ms`); isolated Next.js production `apps/web/Dockerfile` build succeeded (`sha256:064b9326...`); `eval/run_baselines.py` and `eval/run_ablations.py` passed cleanly inside `compose.verify.yaml`; live `worker` runs `extraction_route=qwen3:8b`. Interactive Chrome DevTools audit could not run (`DevToolsActivePort` missing until `chrome://inspect/#remote-debugging` is enabled in Chrome); external Plane/GitHub App SaaS credentials and human academic sign-offs (`ACCEPTANCE.md`) remain external/human items.

## GitHub URL Connect & Active Sync Pass (26 Dec 2026)

- **Flexible URL normalization & read-only active sync** (`services/api/projectbrain/adapters/github_app.py`, `services/api/projectbrain/routes.py`): Added `normalize_repository()` so owners can paste `https://github.com/owner/repo`, `.git` URLs, `git@github.com:owner/repo.git`, subpath URLs, or `owner/repo` cleanly; added `POST /projects/{project_id}/integrations/github/sync` (`HttpxGitHubTransport` against `https://api.github.com`) to pull recent commits, pull requests, and CI workflow runs into `WorkspaceRecord(kind="github_sync")` -> `Project.githubActivity` and record idempotent read-only `"GitHub App"` `EvidenceEvent` items chronologically without mutating task `Done` status or persisting tokens; auto-enabled `GitHub App` for project Owners when available instead of failing `403` prior to manual toggle.
- **Direct UX in Testing & release and Settings** (`apps/web/features/{extensions,records}.tsx`, `apps/web/services/{contracts,http}.ts`, `apps/web/schema.mjs`, `contracts/web.openapi.json`): Added exported `<GitHubControls />` and `<GitHubPanel />` rendered visibly inside **Testing & release** as well as open by default inside **Settings → Integrations → GitHub App**, supporting full GitHub URL paste, optional transient read-only token for private repos, `Bind repository & sync` / `Save without syncing` / `Sync now`, and live synced commit/PR/CI activity rendering.
- **Tests & live rollout** (`services/api/tests/test_integrations.py`, `apps/web/tests/{extensions_clients,screens}.test.mjs`): Verified URL normalization, auto-enable, Observer redaction, token non-leakage, chronological PR+CI `Live repository verification` gate, and UI controls via `bash scripts/verify-docker.sh` (**129 backend tests**, **122 frontend tests**, `tsc --noEmit`) and rebuilt live `api` + `worker` containers via `bash scripts/activate-analysis.sh`.

## Test record and commands

Latest full verification (`bash scripts/verify-docker.sh`) passed **129 backend tests** (zero skipped/failed, including Alembic `0016_indexes` head, pgvector, OR-Tools CP-SAT, P1/P2/retention/free-busy/Sarvam/GitHub webhook & active sync suites, and read-only MCP), **122 frontend tests**, `tsc --noEmit`, `npm run contracts`, and `npm run offline` (`ProjectBrain.html` rebuilt). Isolated runs earlier in the rollout also verified `tests/benchmark_postgres.py` (`median = 158.2 ms`, `p95 = 383.8 ms < 500 ms`), `eval/run_baselines.py`, `eval/run_ablations.py`, `apps/web/Dockerfile` production build, and `compose.prod.yaml` config check. Earlier `scripts/backup-db.sh` / `scripts/restore-db.sh` verified the `T20` restore drill.

```bash
cd /Users/likhith/Projects/projectbrain
(cd apps/web && npm run check && npm test)
# Use an existing Python 3.11 environment with the project's test dependencies.
(cd services/api && python3 -m pytest -q tests/test_sarvam.py)
(cd services/api && python3 -m pytest -q)
```

For PostgreSQL use only a disposable database. The supplied `scripts/verify-docker.sh` runs isolated Compose tests and then uses installed web dependencies for TypeScript and frontend tests. For backend-only verification use the commands below.

```bash
cd /Users/likhith/Projects/projectbrain
(
  set -e
  project="projectbrain-verify-$(date +%s)-$$"
  trap 'docker compose -p "$project" -f compose.verify.yaml down --remove-orphans' EXIT
  docker compose -p "$project" -f compose.verify.yaml up --build --abort-on-container-exit --exit-code-from api-test
)
```

## Where to look

| Area | Relative paths from the project root |
|---|---|
| Specification and status | [Specification](docs/specification/SPEC.md), [backlog](docs/specification/BACKLOG.md), [acceptance](docs/specification/ACCEPTANCE.md), [backend guide](docs/BACKEND.md) |
| Sarvam, usage, evidence | `services/api/projectbrain/` → standup_ai.py, sarvam.py, model_gateway.py, model_policy.py, routes.py, extraction.py |
| Review and allocation | Same package → candidate_reviews.py, memory.py, delegation.py, scheduling.py, capacity.py |
| Client | `apps/web/components/ui.tsx`, `apps/web/app/style.css`, `apps/web/app/landing.css`, `apps/web/features/` → landing.tsx, standup-analysis.tsx, sources.tsx, work.tsx, records.tsx, admin.tsx, verification.tsx, workspace.tsx, operations.tsx, local-dictation.tsx. API bindings in `apps/web/services/http.ts` and contracts.ts |
| Capture | [Extension setup](apps/meeting-capture/README.md), `services/api/projectbrain/local_speech.py` |
| Regression tests | `services/api/tests/test_sarvam.py`, `apps/web/tests/screens.test.mjs`, `apps/web/tests/extended.test.mjs` |
| Deployment & recovery | [Activation script](scripts/activate-analysis.sh), [backup](scripts/backup-db.sh), [restore](scripts/restore-db.sh), `services/api/projectbrain/retention.py`, compose.yaml, compose.prod.yaml, compose.verify.yaml, `deploy/Caddyfile`, `.github/workflows/ci.yml` |
| Exports, adapters & clients | `services/api/projectbrain/{exports,integrations}.py`, `services/api/projectbrain/adapters/`, `services/mcp/server.py`, `adapters/vscode-readonly/`, `apps/web/public/{manifest.webmanifest,sw.js}`, `contracts/web.openapi.json` |
| Evaluation & deliverables | `eval/dev/scenarios.json`, `eval/{run_baselines,run_ablations}.py`, `docs/deliverables/{SRS_AND_ARCHITECTURE,USER_AND_OPS_GUIDE}.md` |

Update this checkpoint after deployment with the running version, test results, any authorized usage and the next unresolved issue. Keep secrets and private meeting content out of the handoff.
