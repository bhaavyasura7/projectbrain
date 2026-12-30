# ProjectBrain: SRS, Architecture & Threat Deliverables

Generated directly from verified repository artifacts ([SPEC.md](../specification/SPEC.md), [DIAGRAMS.md](../specification/DIAGRAMS.md), [DECISIONS_AND_THREATS.md](../specification/DECISIONS_AND_THREATS.md), [models.py](../../services/api/projectbrain/models.py), and [routes.py](../../services/api/projectbrain/routes.py)).

## 1. Problem Statement & Feasibility
Small engineering teams (3–10 members) spend manual effort translating standup notes, PR/CI events, and shifting requirements into task updates, assignments, and risk reports without losing accountability. ProjectBrain separates **evidence proposal** (extraction, search, AI analysis) from **authorized state mutation** (role-checked approval, optimistic project revision lock, transactional outbox/execution receipts).

- **Local-first cost control:** Deterministic local rules, integer micro-INR budgets, `paused` kill switches, and OR-Tools CP-SAT scheduling avoid unbounded LLM spend and arithmetic hallucination (`ADR 003`, `ADR 004`).
- **Operational feasibility:** Tested on PostgreSQL 17 (with optional `pgvector`), SQLite ASGI fallback, FastAPI, Python 3.11 worker, and Next.js 16 + React 19 offline/live UI.

## 2. Authority Matrix & Roles (`SPEC.md` §2)
| Role | Access Scope | Restricted From |
|---|---|---|
| `Owner` | Members, invitations, model budget/kill switch, retention/purge, integration toggles | Approving own proposals without valid preconditions |
| `Lead` | Requirements, ADRs, milestones, scope plans, assignments, replan proposals, reports | Policy budget/integration configuration (`Owner` only) |
| `Developer` | Draft work, check-ins, accepting own assigned proposals, progress/evidence updates | Approving scope, releases, assignments, or another developer's work |
| `QA` | Draft artifacts, recording verified test results / checklists against pinned requirements | Approving scope or member changes |
| `Observer` | Approved reports & anonymized audit action prefixes (`/digest` redacted) | Tasks, raw standups, capacity profiles, `/calendar.ics`, MCP memory/ICS |

## 3. Core Architecture & Data Model Mapping
- **Presentation (`apps/web`):** Multi-view Next.js workspace (`Today`, `Standups`, `Approvals`, `Inbox`, `Board`, `Calendar`, `Timeline`, `Requirements`, `Design & ADRs`, `Testing & release`, `Team capacity`, `Memory & evidence`, `Reports`, `Audit & runs`, `Settings`) + offline single-file HTML (`ProjectBrain.html`) + PWA manifest/static worker.
- **API & Auth Boundary (`services/api/projectbrain/`):**
  - `security.py`, `accounts.py`: `scrypt` salted password hashes, HttpOnly `pb_session`, strict `Origin` + `X-CSRF-Token` checks, and sliding-window `LoginThrottle` (`429` after repeated failures).
  - Relational integrity (`models.py`): Composite `FOREIGN KEY (project_id, ...)` across `tasks`, `dependencies`, `task_history`, `source_versions`, `transcript_segments`, `requirement_versions`, `artifact_versions`, `proposals`, `outbox_events`, `inbox_events`, `jobs`, `local_executions`, `extraction_batches`, `extraction_candidates`, `candidate_reviews`, `memory_claims`, `capacity_revisions`, `scope_plans`, `evidence_events`, and `workspace_records`.
  - Durable worker (`worker.py`, `jobs.py`): Leased claiming (`LEASE_SECONDS = 60`), dead-letter limits (`MAX_ATTEMPTS = 3`), transactional outbox dispatch.
  - Optimization (`scheduling.py`): Earliest-deadline-first weekday slot checker `fits()` + Google OR-Tools `cpsat_plan()` flow formulation.
  - Adapters (`adapters/`): Read-only signed GitHub App webhook (`github_app.py`), guarded Plane mirror (`plane.py`), consented Speech (`speech.py`), and gated P2 (`p2.py`, `services/mcp/server.py`, `adapters/vscode-readonly/`).

## 4. Academic & Literature Scope Note
Original project literature surveys, vendor comparisons (`docs/MODEL_EVALUATION.md`), faculty rubric approvals, sealed human-labeled test sets, and user study evaluations remain human-reviewed deliverables in [ACCEPTANCE.md](../specification/ACCEPTANCE.md).
