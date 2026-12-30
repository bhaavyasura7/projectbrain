# Design diagrams (initial; keep in step with the code)

## Use cases
```mermaid
flowchart LR
  O[Owner] --> M(Manage members and policy)
  L[Lead] --> A(Approve plans and changes)
  L --> R(Run reports)
  D[Developer] --> C(Submit check-in and evidence)
  D --> X(Accept assignment)
  Q[QA] --> T(Record test results)
  V[Observer] --> S(Read approved reports)
```

## Components
```mermaid
flowchart TD
  UI[Next.js workspace] --> API[FastAPI policy boundary]
  API --> DB[(PostgreSQL)]
  API --> Q[Inbox, jobs, outbox]
  Q --> W[Workflow worker]
  W --> DB
  W --> G[Model gateway]
  W --> AD[Adapters: TaskStore, GitHub, transcription, search]
  GH[Webhooks and fixtures] --> API
```

## Core data
```mermaid
erDiagram
  PROJECT ||--o{ MEMBERSHIP : has
  PROJECT ||--o{ TASK : contains
  PROJECT ||--o{ SOURCE_VERSION : stores
  REQUIREMENT ||--o{ REQUIREMENT_VERSION : versions
  TASK ||--o{ DEPENDENCY : precedes
  SOURCE_VERSION ||--o{ MEMORY_CLAIM : supports
  SOURCE_VERSION ||--o{ CANDIDATE : yields
  CANDIDATE ||--o{ PROPOSAL : becomes
  PROPOSAL ||--o{ APPROVAL : receives
  PROPOSAL ||--o| EXECUTION : applies
  REQUIREMENT_VERSION ||--o{ TRACE_EDGE : links
  TEST_CASE ||--o{ TEST_RESULT : has
```

## Standup to execution
```mermaid
sequenceDiagram
  participant U as User
  participant A as API
  participant W as Worker
  participant M as Model
  participant L as Lead
  U->>A: upload transcript
  A->>W: durable job
  W->>M: bounded context
  M-->>W: typed candidates
  W->>W: validate and match
  W->>A: proposals
  L->>A: approve exact revision
  A->>A: recheck and apply in one transaction
  A-->>L: result and audit
```

## Proposal states
```mermaid
stateDiagram-v2
  [*] --> needs_clarification
  [*] --> pending
  needs_clarification --> pending: corrected
  pending --> awaiting_acceptance: assignment approved
  awaiting_acceptance --> applying: accepted
  pending --> applying: approved
  pending --> rejected
  pending --> stale
  pending --> expired
  pending --> superseded: edited
  awaiting_acceptance --> rejected
  awaiting_acceptance --> stale
  applying --> applied
  applying --> failed
  applying --> unknown
  unknown --> applied: reconciled
  unknown --> failed: reconciled
```
