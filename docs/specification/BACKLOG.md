# Backlog

Milestone order, not calendar dates. Each item: requirements → done when.

## M1 Risk spikes and foundation
- [x] B01 Repo, Compose, CI (`.github/workflows/ci.yml`), pinned versions, verification scripts (`scripts/verify-docker.sh`) (NFR-08) → fresh clone runs
- [x] B02 Auth, projects, invitations, roles (FR-01, NFR-01) → T01 verified (`test_identity.py`, `test_postgres.py`)
- [x] B03 TaskStore contract and local store (FR-02) → T04, contract tests verified
- [x] B04 Source versions, transcript paste, structured check-in (FR-06) → versions immutable & exact spans verified
- [x] B05 Model gateway, config, fake provider, Sarvam V2 gateway, usage and cost logging (FR-10, FR-16) → T23, T24 verified
- [ ] B05a Text model comparison per docs/MODELS.md → offline three-run scorer in `projectbrain.comparison` and preflight ready (`docs/MODEL_EVALUATION.md`); awaiting human paid-trial approval & selection
- [x] B06 Evaluation format and first labelled dev scenarios (`eval/dev/{model-smoke,scenarios}.json`) → scorer tested (`test_evaluation.py`)
**Gate:** project isolation and local source and task path work.

## M2 Workspace and artifacts
- [x] B07 Task UI, board, calendar, timeline, agenda (FR-03, NFR-02) → shared snapshot & wizard dialogs verified; browser WCAG/load audit open
- [x] B08 Requirements and versions (FR-04) → verified (`test_requirements.py`)
- [x] B09 ADRs, documents, test cases and results, trace links, definition of done (FR-05) → verified (`test_artifacts.py`, `test_evidence.py`)
- [x] B10 Proposal, approval, execution, audit (FR-15, NFR-05) → T06, T07, T12 verified
- [x] B11 Durable inbox, outbox, jobs, leases, dead letter (NFR-04, NFR-07) → T11 verified (`test_jobs.py`, `test_postgres.py`)
**Gate:** UI with persisted state; deterministic actions applied and audited.

## M3 Standup and memory
- [x] B12 Extraction, validation, matching, clarification (FR-10) → T02, T08 verified
- [x] B13 Review screen, commitments, agenda, corrections (FR-06) → verified (`test_candidate_reviews.py`, `test_agenda.py`)
- [x] B14 Project memory, contested claims, query, purge (FR-08) → T14 & pgvector invalidation verified (`test_memory.py`, `test_postgres.py`)
**Gate:** evidence-backed standup proposal.

## M4 Planning and delegation
- [x] B15 Profiles, skills, availability, capacity (FR-07) → verified (`test_capacity.py`)
- [x] B16 Draft planning, coverage and duplicate checks, scope review (FR-11) → verified (`test_scope_plans.py`)
- [x] B17 Greedy, beam/branch-and-bound and CP-SAT (`ortools` `cpsat_plan`) delegation, acceptance step (FR-12) → T03 & 20-task CP-SAT optimality verified (`test_scheduling.py`, `test_delegation.py`)
**Gate:** no constraint violation on test scenarios.

## M5 Monitoring and replanning
- [x] B18 GitHub fixture replay, event ingestion, verification rules (FR-13) → T05, T13 verified (`test_evidence.py`)
- [x] B19 Dependency impact and alternatives (FR-14) → T16 verified (`test_monitoring.py`)
- [x] B20 Risks, inbox, reminders, reports, release checklist (FR-09) → T17 verified (`test_monitoring.py`)
- [x] B21 Run history, explanations, budgets, kill switch, reservation reconciliation (`reconcile_runs`) (FR-16, NFR-06) → T11, T18, T24 verified (`test_model_gateway.py`)
**Gate:** full review, execute, monitor loop. P0 feature freeze.

## M6 Hardening and evaluation
- [x] B22 Security, isolation, load tests (`benchmark_postgres.py` PostgreSQL 17 10 users, `LoginThrottle`, HTTP headers) (NFR-01 to 03) → T19 backend/PostgreSQL verified (browser WCAG screen-reader audit still needs interactive browser run)
- [x] B23 Deploy (`compose.prod.yaml`, `deploy/Caddyfile`), backup, restore, retention, redaction (NFR-08) → T15, T20 verified locally (`test_retention.py`, `scripts/{backup-db,restore-db}.sh`)
- [ ] B24 Baselines, ablations, sealed evaluation, usability study → B0/B1/B2 deterministic baselines (`eval/run_baselines.py`) & ablations (`eval/run_ablations.py`) measured; B2/B2+V/H comparison validation implemented. Frozen-model run, sealed test set & usability study open (Humans)
**Gate:** local P0 test suites pass; sealed human study & paid model runs open.

## M7 P1 integrations
- [x] B25 GitHub App, read-only (`adapters/github_app.py`, `/integrations/github/webhook`) (FR-17) → signature, redelivery, isolation verified (`test_integrations.py`; live GitHub App install external)
- [x] B26 Plane adapter (`adapters/plane.py`) (FR-17) → T09 unknown-lock & T21 disconnect-pause verified (`test_integrations.py` fault transport; live Plane workspace external)
- [x] B27 Transcription adapters: upload handler, local Whisper & Sarvam boundary (`adapters/speech.py`) (FR-18) → T10 degrade, T14 purge, T26 original-quote rule verified (`test_integrations.py`, `test_local_speech.py`; live Saaras batch API external)
- [ ] B27a Speech comparison per docs/MODELS.md → offline scorecard tested. Consented audio, human references and selection pending
- [x] B28 ICS export, notification digest, retrieval source viewer → `/projects/{id}/calendar.ics`, `/projects/{id}/digest` (`exports.py`, `test_monitoring.py`), web `ics()` & Project brief source viewer (scheduled auto-delivery open)

## M8 P2 integrations (each behind a flag, FR-19 → T22)
- [x] B29 Meetily import and export (`adapters/p2.py`, `test_integrations.py`)
- [x] B30 Khoj project-scoped read-only adapter (`adapters/p2.py`, `test_integrations.py`)
- [x] B31 Google free/busy consented availability adapter (`adapters/p2.py`, `test_integrations.py`)
- [x] B32 Browser capture (`apps/meeting-capture/`, `adapters/p2.py`) and VS Code read-only view (`adapters/vscode-readonly/`, `extensions_clients.test.mjs`)
- [x] B33 PWA (`apps/web/public/{manifest.webmanifest,sw.js}`) and read-only MCP (`services/mcp/server.py`, `test_integrations.py`)
- [ ] B34 Optional Recall native caption adapter and owner controls implemented (`adapters/recall.py`, `test_meeting_sessions.py`, `features/live-meetings.tsx`). Consented live provider acceptance pending. See `docs/BACKEND.md`.
