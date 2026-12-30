# Evaluation protocol

All targets are proposals. Report measured values only.

## Data
- 80 to 120 timestamped scenarios across 3 synthetic projects: standups, scope changes, dependencies, overload, uncertainty, duplicate and malicious events, no-action cases.
- Consented short audio samples for transcription.
- Split by project or scenario family **before any prompt tuning**: development and sealed test. Humans keep the test set outside the repository.
- Two reviewers label tasks, owner, date, condition, evidence, expected actions and valid alternatives. Report agreement and adjudication.

## Model selection
Follow `docs/MODELS.md` using development data only. B2, B2+V and H must use the same frozen model and parameters. Model comparison is reported separately from the harness comparison.

## Comparators
| Id | Method |
|---|---|
| B0 | manual update by consented participants |
| B1 | structured input with deterministic rules |
| B2 | same model, evidence and token budget; schema output, no verified graph or solver; simulated actions |
| B2+V | B2 with the same validator and policy checks (added to the original design, for a fairer comparison) |
| H | full harness |

Ablations: remove temporal memory, verified graph or optimiser one at a time in a sandbox. Permission policy stays on.

## Metrics
| Metric | Target |
|---|---|
| Action extraction micro F1 (action, owner, date, condition; also each separately and abstention) | ≥ 0.85 |
| Delegation feasibility, with coverage and unassigned rate | 100% on test cases |
| Impact detection F1, direct and transitive | ≥ 0.80 |
| Evidence faithfulness, human reviewed | ≥ 0.90 |
| Unauthorised or duplicate local writes | 0 |
| Median reviewer minutes against manual, including corrections | exploratory ≥ 30% less |
| Tokens, cost per accepted action, p50 and p95 latency, word error rate, correction rate, false alerts per 100 events | report |

Feasibility and write safety are engineering checks enforced by design. Do not present them as research findings.

## Procedure
1. Tune on development data only.
2. Freeze model, prompts, rules and code; tag the commit.
3. Run paired comparisons; log hardware, seed and versions.
4. Repeat stochastic runs at least three times; report spread and failures.
5. Keep functional pass rates, AI accuracy and human-corrected outcomes separate.
6. LongMemEval is an optional, separate memory benchmark.
7. Report limitations. A missed target is a result, not something to hide.
