# Frontend coverage and open gates

The web slice spans the backlog. M1–M6 acceptance, external integrations, model selection, sealed evaluation and human approvals remain open. The original full-system gates have not been signed off. P1 and P2 are inactive by default. The synthetic demo is single-browser and uses localStorage, with a session-level key cache. It does not enforce a security boundary or support concurrent writers. No real data should be used.

| ID | Implemented surface / principal module | Remaining work |
|---|---|---|
| FR-01 | access, workspace, admin · sign-in, role views, onboarding, invitation response, revocation, project switching | Identity provider, real invitation delivery and project authorization |
| FR-02 | work, domain · CRUD, workflow, labels, priority, dependencies, history, cycle checks | Transactional storage and concurrent edits |
| FR-03 | work, planning · board drag and keyboard form, calendar, timeline, dependency arrows, proposals and agenda | Live agenda data, browser accessibility and load audits |
| FR-04 | records, verification · sources, linked scope, version comparison, criteria, downstream tasks | Durable provenance, server impact graph |
| FR-05 | records, verification, planning · ADR alternatives, documents, test versions, trace map, per-item checklist and exceptions | Authoritative reviewer and link validation |
| FR-06 | sources, transcript · text and caption import, consent, speaker and time editing, structured check-ins, corrected versions, purge | Server normalization, access restrictions and retention |
| FR-07 | admin · skills, reviewed consent, hours, date range, reserves, revisions | Authoritative attestations and multiple overlapping availability windows |
| FR-08 | sources, verification · historical and contested facts, search filters, corrections and supersession | Semantic ranking, merging equivalent claims, index purge. Demo uses exact title conflict detection and omits undated task snapshots in as-of searches |
| FR-09 | admin, domain · risk inbox, read state, lead questions, report snapshots and approvals | Background delivery and durable alert fingerprints |
| FR-10 | standup-plan, review · source quotations, line and time, deadlines, decisions, commitments, reported work, clarification | English rules for up to 500 segments per source. Multilingual extraction, scoped retrieval, glossary and model validation require services |
| FR-11 | records · one draft per criterion, coverage count, estimates, multiple predecessors, duplicate checks | Multi-input decomposition and solver-based planning |
| FR-12 | planning, work · priority-first batch preview, skill, capacity, date and predecessor checks, alternatives, approval and acceptance | Global optimizer and concurrent reservations |
| FR-13 | records, domain · repository replay, latest commit and CI, QA by version and criterion, checklist evidence, exceptions | Signed event ingestion, live repository and branch truth |
| FR-14 | work, planning · working-day impact, unknowns, keep date, resequence, ask lead, date proposals with predecessor guards | Authoritative scheduling, business calendars and atomic apply |
| FR-15 | review · diff, citation, version, role, conflict, edit, reject, rebuild, accept, audit | Canonical hashes, durable reconciliation and idempotency |
| FR-16 | admin, operations · run history, caps, pause, usage display, retention preview and recovery | Worker execution, provider fallback, metering, retention enforcement |
| FR-17 | extensions, operations, `services/api/projectbrain/adapters/{github_app,plane}.py` · signed GitHub webhook ingestion, guarded Plane mirror, disconnect pause & uncertain write lock | Live SaaS OAuth tokens & production Plane webhook subscription |
| FR-18 | extensions, operations, `services/api/projectbrain/adapters/speech.py` · consented audio upload, unavailable fallback, recording expiry & purge, original-language quote rule | Live Saaras batch key activation & B27a paid speech comparison |
| FR-19 | extensions, `services/api/projectbrain/{integrations,adapters/p2}.py`, `services/mcp/server.py`, `adapters/vscode-readonly/`, `apps/meeting-capture/`, PWA `manifest.webmanifest`/`sw.js` | Live third-party SaaS credentials/stores (Meetily, Khoj, Google Calendar, Slack/Meet bot) remain flag-gated ops |
| P1 extras | `.ics` export (`apps/web/services/planning.ts`, `GET /projects/{id}/calendar.ics`), plain-text role-scoped digest (`GET /projects/{id}/digest`), original source & Project brief viewer, release checklist | Scheduled push delivery, remote feeds and external source sync |

## Web decisions

- ADR 008. The HTTP service uses authenticated project snapshots for all workspace data.
- ADR 009. Next.js, React, TypeScript, Tailwind utilities and CSS tokens. Native drag events, a keyboard-operable task form and a custom calendar substitute for dnd-kit and FullCalendar, unavailable in the offline cache. Node's test runner and server-render checks substitute for Vitest and browser automation here.
- ADR 010. The offline HTML path has been retired. Fixture code lives under tests/support.

- ADR 011. Use project-scoped HTTP commands for writes and derive previews from the authorized snapshot.

## Verification

The supplied local test and build logs cover fixture commands, snapshot and transport checks, populated and empty screen rendering and dialog rendering. Tests named with T identifiers cover the indicated local portion only. T07 tests sequential replay, not concurrency. T13 tests fixture deduplication, not signatures. The test data is generated at runtime with random identifiers and relative dates. These are engineering checks, not the research evaluation protocol. No sealed data was used.

NFR-01, 04–08 need service-side isolation, signature checks, persistent transactions, worker recovery, budget enforcement, deployment and backup tests. NFR-02 and 03 still need a browser audit, assistive technology walkthrough and measured load tests. Localhost smoke checks covered the public page, sign-in account selector and all 15 workspace views across light and dark sessions. The final checklist selector was checked without submitting. No browser mutations were used to validate real service behavior. On desktop and at 390 px, verify sidebar or mobile menu, readable date and greeting, horizontal calendar scroll, visible keyboard focus, dialog Escape and focus return, command search, role switching and the walkthrough in README. Test real auth, CSRF and expired sessions against staging. No SLA, AI metric or cost claim is made.

Theme tests cover both preference paths and contrast on selected solid-color surfaces. The public landing route and offline hash links have render tests. Full responsive, assistive technology, visual regression and cross-browser checks are still open.
