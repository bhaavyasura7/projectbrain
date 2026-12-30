# Instructions for AI agents

## Read order
`SPEC.md` → `docs/DIAGRAMS.md` → `docs/DECISIONS_AND_THREATS.md` → `ACCEPTANCE.md` → `BACKLOG.md` → `EVALUATION.md` → `docs/MODELS.md`.
This pack replaces any earlier one-month spec. `SPEC.md` wins over other files.

## Working rules
1. Work through `BACKLOG.md` in milestone order. Take one item at a time.
2. Before coding, state the item, its requirement ids and your plan. Ask if anything is ambiguous.
3. Write tests with the code. An item is done only when its acceptance tests and earlier tests pass.
4. At each milestone gate, stop, report results and wait for human approval.
5. Model output never changes domain data directly. Only the command layer writes, after checks.
6. Never read, create or tune against the sealed test set.
7. Never invent results, metrics, citations or third-party API behaviour. Check official docs, pin versions and record the version checked. Leave unmeasured values as `TBD`.
8. Never commit secrets. Never delete or weaken a test to pass.
9. P1 work starts only when all P0 gates pass. P2 starts only when P1 is accepted or explicitly skipped.
10. Every integration sits behind an adapter with a fake implementation. P0 must run with no external service.
11. Never hard-code a model id or price. Read `config/models.yaml`. Make no paid call without human approval and a budget above zero.
12. Record design changes as ADRs and update the traceability table.
