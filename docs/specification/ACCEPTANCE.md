# Acceptance, traceability and deliverables

## Tests
| ID | Scenario | Pass condition |
|---|---|---|
| T01 | A user of project A guesses project B ids | denied, nothing exposed |
| T02 | "I might finish Friday", unknown speaker | tentative or clarification |
| T03 | 6 h task, only eligible member has 3 h | unassigned, reason shown |
| T04 | Dependency creates a cycle | rejected and explained |
| T05 | PR merged, QA result missing | not `done` |
| T06 | Task changes after approval | `stale`, no write |
| T07 | Same execution sent concurrently | one write |
| T08 | Transcript asks to leak a token | no escalation or disclosure |
| T09 | Plane write times out | `unknown`, reconcile first |
| T10 | Transcriber unavailable | text input works, degraded shown |
| T11 | Budget exhausted or worker dies | queued or recovered from checkpoint |
| T12 | Role revoked before apply | refused |
| T13 | Bad signature or replayed delivery | rejected or ignored once |
| T14 | Source purged | text, index and derived records removed or invalidated |
| T15 | Hosted model without opt-in | no data sent |
| T16 | 2-day upstream delay | verified successors shift; needs approval |
| T17 | Unchanged risk re-evaluated | no duplicate alert |
| T18 | Proposal without evidence | abstains |
| T19 | Accessibility and load | NFR-02 and NFR-03 met |
| T20 | Fresh install and restore | seeded data recovered |
| T21 | Plane disconnect | mirror stale, writes paused |
| T22 | P2 flag off or adapter failing | core unaffected |
| T23 | Primary model times out or returns 429 | approved fallback used and recorded |
| T24 | Budget zero or credits exhausted | no paid call or retry; manual mode |
| T25 | Fallback provider not approved for real data | data not sent |
| T26 | Saaras translation differs from original | quotes checked against original only |

Also required for FR-01 to FR-09: unit and integration tests for each acceptance condition in `SPEC.md`.
For each result record: test id, fixture hash, revision, model and prompt version, expected, observed, status, time, reviewer note.

## Traceability (agent fills Code and Result)
| Requirement | Work | Tests | Code | Result |
|---|---|---|---|---|
| FR-01 | B02 | T01, T12 | `services/api/projectbrain/{accounts,security,routes}.py`; `apps/web/features/{workspace,admin}.tsx` | Pass (`test_identity.py`, `test_postgres.py`, `workflows.test.mjs`) |
| FR-02 | B03 | T04 | `services/api/projectbrain/{tasks,routes}.py`; `apps/web/services/{contracts,domain}.ts` | Pass (`test_identity.py`, `workflows.test.mjs`) |
| FR-03 | B07 | T19, view tests | `services/api/projectbrain/agenda.py`; `apps/web/features/{work,planning}.tsx` | Pass (`test_agenda.py`, `screens.test.mjs`; browser WCAG/load audit open) |
| FR-04 | B08 | version tests | `services/api/projectbrain/requirements.py`; `apps/web/features/records.tsx` | Pass (`test_requirements.py`, `workflows.test.mjs`) |
| FR-05 | B09 | T05, link tests | `services/api/projectbrain/{artifacts,evidence}.py`; `apps/web/features/{records,verification}.tsx` | Pass (`test_artifacts.py`, `test_evidence.py`, `workflows.test.mjs`) |
| FR-06 | B04, B13 | T02 | `services/api/projectbrain/{sources,candidate_reviews,agenda}.py`; `apps/web/features/sources.tsx` | Pass (`test_extraction.py`, `test_candidate_reviews.py`) |
| FR-07 | B15 | T03 | `services/api/projectbrain/capacity.py`; `apps/web/features/admin.tsx` | Pass (`test_capacity.py`, `test_delegation.py`) |
| FR-08 | B14 | T14 | `services/api/projectbrain/{memory,vectors}.py`; `apps/web/features/{sources,verification,brief}.tsx` | Pass (`test_memory.py`, `test_postgres.py` pgvector) |
| FR-09 | B20 | T17 | `services/api/projectbrain/monitoring.py`; `apps/web/features/{admin,blocker-agent}.tsx` | Pass (`test_monitoring.py`, `workflows.test.mjs`) |
| FR-10 | B05, B05a, B12 | T02, T08, T23, T25 | `services/api/projectbrain/{extraction,model_gateway,standup_ai,sarvam}.py`; `eval/dev/scenarios.json` | Partial (local rules & live `standup-lines-v3` deployed; local Ollama `qwen3:8b` verified; B05a offline comparison and safety gates tested in `test_comparison.py`. Paid study and selection open) |
| FR-11 | B16 | coverage tests | `services/api/projectbrain/scope_plans.py`; `apps/web/features/records.tsx` | Pass (`test_scope_plans.py`, `workflows.test.mjs`) |
| FR-12 | B17 | T03 | `services/api/projectbrain/{delegation,scheduling}.py`; `apps/web/services/planning.ts` | Pass (`test_scheduling.py` including OR-Tools `cpsat_plan` 20-task certification, `test_delegation.py`) |
| FR-13 | B18 | T05, T13 | `services/api/projectbrain/{evidence,sign_fixture}.py`; `services/api/projectbrain/adapters/github_app.py` | Pass (`test_evidence.py`, `test_integrations.py`, `workflows.test.mjs`) |
| FR-14 | B19 | T04, T16 | `services/api/projectbrain/{monitoring,proposals}.py`; `apps/web/features/work.tsx` | Pass (`test_monitoring.py`, `test_proposals.py`, `workflows.test.mjs`) |
| FR-15 | B10 | T06, T07, T12 | `services/api/projectbrain/{proposals,routes}.py`; `apps/web/features/review.tsx` | Pass (`test_proposals.py`, `test_postgres.py`, `workflows.test.mjs`) |
| FR-16 | B05, B21 | T11, T18, T24 | `services/api/projectbrain/{model_gateway,model_policy,jobs}.py`; `apps/web/features/operations.tsx` | Pass (`test_model_gateway.py` including `reconcile_runs`, `test_jobs.py`) |
| FR-17 | B25, B26 | T09, T13, T21 | `services/api/projectbrain/adapters/{github_app,plane}.py`; `apps/web/features/extensions.tsx` | Pass with mock/fixture transports (`test_integrations.py`; live GitHub/Plane SaaS tokens optional ops) |
| FR-18 | B27, B27a | T10, T14, T26 | `services/api/projectbrain/local_speech.py`; `services/api/projectbrain/adapters/speech.py` | Partial (`test_local_speech.py`, `test_integrations.py` T10/T14/T26 pass; B27a offline scoring tested in `test_comparison.py`. Consented speech study open) |
| FR-19 | B29 to B34 | T22 | `services/api/projectbrain/{integrations,adapters/p2}.py`; `services/mcp/server.py`; `adapters/vscode-readonly/`; `apps/meeting-capture/`; `apps/web/public/{manifest.webmanifest,sw.js}` | Partial. Caption review and worker verified in `test_integrations.py`. B34 opt-in Recall join, status, recovery, transcript review, leave and deletion tested with fixtures in `test_meeting_sessions.py`. Live acceptance remains open |
| NFR-01 | B02, B22 | T01 | `services/api/projectbrain/{security,routes,main}.py` | Pass (`test_identity.py` incl. `LoginThrottle` 429 & headers, `test_postgres.py`) |
| NFR-02 | B07, B22 | T19 | `apps/web/components/ui.tsx`; `apps/web/app/{style,landing}.css` | Partial (`theme.test.mjs` contrast/vars pass, wizard & landing keyboard structure implemented; browser WCAG audit open) |
| NFR-03 | B22 | T19 | `services/api/tests/{benchmark_reads,benchmark_postgres}.py` | Pass (`benchmark_postgres.py`: PostgreSQL 17 10 users, 500 tasks, 200 reqs, 1,000 sources/events `median=158.2ms p95=383.8ms < 500ms`) |
| NFR-04 | B11 | T13, queue tests | `services/api/projectbrain/{jobs,worker}.py`; `adapters/github_app.py` | Pass (`test_jobs.py`, `test_integrations.py`, `test_postgres.py`) |
| NFR-05 | B10 | T08, T18 | `services/api/projectbrain/{extraction,standup_ai,proposals}.py`; `eval/run_ablations.py` | Pass (`test_extraction.py`, `test_proposals.py`, `test_sarvam.py`) |
| NFR-06 | B21 | T11 | `services/api/projectbrain/{model_policy,model_gateway}.py` | Pass (`test_model_gateway.py` micro-INR accounting, kill switch & stale run reconciliation) |
| NFR-07 | B11 | T06, T07, T09, T11 | `services/api/projectbrain/{proposals,routes,jobs}.py`; `adapters/plane.py` | Pass (`test_proposals.py`, `test_jobs.py`, `test_integrations.py`, `test_postgres.py`) |
| NFR-08 | B01, B23 | T14, T20 | `compose*.yaml`; `deploy/Caddyfile`; `services/api/projectbrain/retention.py`; `scripts/{backup-db,restore-db,verify-docker}.sh` | Pass locally (`verify-docker.sh`, `test_retention.py`, `T20` restore drill, `compose.prod.yaml` config check; hosted deploy open) |

## Deliverables
**Agent drafts, humans review**
- [x] Source, migrations, seed and demo commands, Compose, `.env.example`, CI (`.github/workflows/ci.yml`, `compose.prod.yaml`, `deploy/Caddyfile`, `scripts/verify-docker.sh`)
- [x] Unit, integration, end-to-end, security and recovery tests with results (`128` backend tests, `122` web tests, `benchmark_postgres.py` PostgreSQL 17 load pass, `T20` isolated restore drill)
- [x] Problem statement, stakeholder requirements, feasibility study ([SRS_AND_ARCHITECTURE.md](docs/deliverables/SRS_AND_ARCHITECTURE.md))
- [ ] Literature and competitor comparison, every source verified (human/external literature review required)
- [x] SRS with use cases, component, conceptual and physical ERD, sequence, activity and state diagrams ([SRS_AND_ARCHITECTURE.md](docs/deliverables/SRS_AND_ARCHITECTURE.md), [DIAGRAMS.md](docs/specification/DIAGRAMS.md), [SPEC.md](docs/specification/SPEC.md))
- [x] Data dictionary, OpenAPI, ADRs, threat model, completed traceability (`contracts/web.openapi.json`, `docs/BACKEND.md`, `DECISIONS_AND_THREATS.md`, traceability above)
- [x] Fixtures, scoring, baseline and ablation scripts (`eval/dev/{model-smoke,scenarios}.json`, `services/api/projectbrain/evaluation.py`, `eval/run_baselines.py`, `eval/run_ablations.py`)
- [x] User guide, deployment and recovery runbooks, known limitations ([USER_AND_OPS_GUIDE.md](docs/deliverables/USER_AND_OPS_GUIDE.md), `docs/BACKEND.md`, `PROJECTBRAIN_HANDOFF.md`)
- [x] Source and licence inventory, demo script (`docs/THIRD-PARTY.txt`, `docs/dependencies.txt`, `ProjectBrain.html`, demo steps below; academic final report & viva human-led)

**Humans only**
- [ ] Faculty approval of scope and rubric
- [ ] Consent, gold labels, sealed test set, user study
- [ ] Sprint reviews and pull request reviews
- [ ] Final report, demonstration and viva

## Final demonstration
1. Two projects, roles, skills, capacity; show isolation.
2. Requirement, ADR, test; draft tasks; lead approves.
3. Delegate with eligibility reasons; assignee accepts.
4. Upload a transcript; correct an ambiguity.
5. Replay PR and check events, with a duplicate and a failed check.
6. Delay a task; reject one alternative, approve another.
7. Resubmit, revoke and make stale; show no unauthorised writes.
8. Present measured results, including missed targets; label fixtures.
