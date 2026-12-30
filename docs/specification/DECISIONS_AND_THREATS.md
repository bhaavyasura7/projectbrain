# Initial decisions, threats and fallbacks

## Decisions
| ADR | Decision | Reason |
|---|---|---|
| 001 | Local TaskStore is the default; one task authority per project | Avoid two systems of record |
| 002 | Typed state machine with PostgreSQL jobs | Small, testable, recoverable |
| 003 | Model proposes; command layer writes | Authorisation and audit |
| 004 | Deterministic scheduling and delegation | Arithmetic is not a model task |
| 005 | Own project-scoped retrieval; Khoj optional | Isolation; Khoj is in maintenance mode |
| 006 | Assignment needs lead approval and assignee acceptance | Human accountability |
| 007 | Models are configuration, chosen by evaluation | Prices and model ids change |
| 008 | Compare saved development runs offline, with explicit actual model and reviewed outcomes | Prevent automatic spending, fallback contamination and selection on sealed data |
| 009 | Import text bodies separately from time and speaker fields. Keep missing times unknown. | Preserve source evidence through review and avoid fabricated time ranges |
| 010 | Record meeting consent separately from joining | A consent record alone proves neither a provider connection nor attendance |
| 011 | Restrict hosted meeting joins to one approved project and its owner, commit a receipt before sending and reconcile by metadata | Prevent cross-project billing and duplicate joins. Allow leave and deletion after disconnect |

## Threats
| Threat | Control | Test |
|---|---|---|
| Cross-project leakage | scoped queries before retrieval, separate adapter credentials | T01 |
| Prompt injection, poisoned memory | data-only treatment, schema, allowlist, reviewed promotion | T08 |
| Unauthorised action | role check at review and apply, patch hash, revision | T06, T12 |
| Webhook spoofing or replay | HMAC, unique delivery id, repo binding, size cap | T13 |
| Audio and transcript exposure | consent, access limits, purge | T14 |
| Model data exposure | local default, redaction, opt-in hosted | T15 |
| Fallback sends data to an unapproved provider | per-provider approval | T25 |
| Duplicate or lost work | idempotency, leases, reconciliation | T07, T09, T11 |

## Fallbacks
| Failure | Behaviour |
|---|---|
| Plane unavailable | local mode; never a shadow write |
| Audio fails | corrected text or check-in, labelled degraded |
| Model fails | human entry and rules; record the AI failure |
| No feasible plan | unassigned or unknown, show violated constraints |
| GitHub unavailable | labelled fixture replay or manual evidence |
| Budget exhausted | queue or manual review |

Manual fallback keeps the software usable. It never counts towards AI metrics.

## Licences
The source document lists Plane as AGPL-3.0, Khoj as AGPL-3.0-or-later, and Plane MCP, Meetily and Whisper as MIT. Verify the licence of every installed version, model and asset before use or distribution.
