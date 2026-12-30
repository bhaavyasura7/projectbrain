# B05a: first text-model comparison (preflight)

Docker verification passed on 25 December 2026 based on the user's terminal log.
No model API calls have been made. Actual model comparison remains a gate, deferred by the user until API purchases.
The development-only fixture set is `eval/dev/model-smoke.json`: ten original
synthetic examples, including Telugu-English, ambiguity, injection and no-action
cases. These are not sealed evaluation data. Expected quotes are exact source
substrings; candidate classifications are provisional for human review.

## Candidate endpoint and reference

Sarvam's official V2 chat-completions reference:
https://docs.sarvam.ai/api-reference/chat/chat-completions-v2

Token Factory:
https://docs.sarvam.ai/api/token-factory

Pricing:
https://docs.sarvam.ai/api/getting-started/pricing

Documentation checked 2026-12-25. The V2 endpoint takes a model ID and messages,
supports JSON output, and reports prompt/completion tokens. The documented
completion token limit includes reasoning. The existing config includes four
comparison candidates available through Sarvam; GLM-5.3 remains escalation-only.
Do not send real meetings in this trial. Recheck provider pricing before executing,
especially after the stated end-of-2026 promotional period.

## First paid trial estimate (not an invoice or guaranteed vendor maximum)

Assume 10 synthetic requests per candidate, 2,000 input and 512 output tokens per
request, at the documented rates (INR per 1M tokens):

| Candidate | Input | Output | Estimated 10-case cost (INR) |
|---|---:|---:|---:|
| sarvam-105b | 10 | 25 | 0.328 |
| deepseekv4.1-flash-1214 | 14 | 55 | 0.5616 |
| glm5.3-flash | 13.5 | 45 | 0.5004 |
| qwen38-27b | 18 | 230 | 1.5376 |
| Total | | | 2.9276 |

A second attempt for every case at these assumed token counts would double that
estimate to about INR 5.86 before tax. Actual measured tokens, prices, credits,
reasoning usage and taxes may differ. Proposed maximum approved trial budget:
INR 10, subject to the user's explicit approval and provider-side limits.

## Before executing

1. Obtain explicit user approval for the trial budget.
2. User configures their own API key locally, never in chat or Git.
3. Implement and test a V2 adapter with mocked transport, explicit output limits,
   provider-specific token accounting, and safe failure behavior before real calls.
4. Execute synthetic smoke tests, log actual responses, quotes, latency and costs;
   leave failed or ambiguous results labelled. No model may directly mutate tasks.
5. Human reviewers inspect the labels and scorecard; do not select a production
   model until the evaluation gates are met. No sealed test material is used.

B05a remains pending: no real candidates have been evaluated or selected.

## B06 offline scorer

Run from the repository root with the API Python environment:

```sh
PYTHONPATH=services/api python -m projectbrain.evaluation --cases eval/dev/model-smoke.json --predictions eval/dev/predictions.example.json
```

The included hand-authored example intentionally supplies only two of ten cases; it is not a model run and eight cases are missing. Development predictions must use the scorer's run format (see
`services/api/tests/test_evaluation.py` for a synthetic example). The scorer
reports exact source/quote extraction metrics, field-level scores when labelled,
abstention, duplicates, missing cases, cost/usage coverage, latency and language
breakdowns. A scored synthetic fixture is not evidence of real model quality.
Sealed data are untouched.

## Procurement recheck (25 Dec 2026)

Official pricing: https://docs.sarvam.ai/api/getting-started/pricing
Official dashboard: https://indus.sarvam.ai/

Sarvam lists a Pay as You Go plan with no monthly fee, plus INR 100 of shared
credits for verified signups. Token Factory provides the listed serverless
Sarvam, GLM, DeepSeek and Qwen models, and the same credit pool covers speech.
Do not purchase separate vendor subscriptions for the initial test. Use free
credits only after authorizing a synthetic trial and implementing the safe
provider adapter; the application remains local/fake until then.

Illustrative monthly workload: 430,000 uncached input tokens, 74,000 output
tokens (including reasoning), 20 x 15-minute standups. At the current GLM-5.3
Flash published rate (INR 13.5 input / 45 output per million), text is INR 9.135
before GST; 300 minutes of speech at INR 0.49/min is INR 147, or INR 177 with
batch diarization at INR 0.59/min. Total INR 156.14 or INR 186.14 before GST,
extra attempts, testing and hosting. Local transcription/paste removes the
hosted speech charge. These are assumptions, not measured costs or guarantees.
Sarvam 105B and selected DeepSeek rates are introductory through 2026;
recheck before charging after expiry. The text winner must be chosen by the
development evaluation, not advertised model size. No provider credentials
have been collected or calls made.

## Development comparison checkpoint · 27 December 2026

Run the offline scorer from the repository root in the API Python environment. It reads a local bundle and prints aggregate JSON. It makes no provider requests. Keep private input outside the repository.

```sh
PYTHONPATH=services/api python3 -m projectbrain.comparison text /path/to/text.json
PYTHONPATH=services/api python3 -m projectbrain.comparison harness /path/to/harness.json
PYTHONPATH=services/api python3 -m projectbrain.comparison speech /path/to/speech.json
```

**Text and harness input.** Use a JSON object with `split` set to `development`, `cases` containing the development scenario array and `runs` containing saved prediction documents from the existing evaluator. Each run has a unique run_id, split, model, method, prompt_version, parameters object, positive integer token_budget, fallback set to false and one result for every case. In addition to the usual case_id, status, candidates, input_tokens, output_tokens, cost_inr and latency_ms, each result records actual_model, schema_valid, disallowed_action, attempts and the human-reviewed accepted_actions count. Include the cost and latency of retries. Missing evidence prevents selection. Unlabelled fields remain unknown. Invention counts apply to explicit null reference labels on matched actions.

Use three distinct full development runs per model after the ten-case smoke check. Keep method, prompt version, parameters and token budget fixed. The text report suggests the lowest cost per accepted action within 0.02 of the strongest eligible pooled action and labelled-field micro F1. The gates require 98% valid completed responses, 95% exact source quotes, at most two attempts, complete measurements and no disallowed actions. The actual model must match the declared one. A human makes the final selection. Harness mode instead requires three runs each of B2, B2+V and H using a single frozen configuration. It does not select a model.

**Speech input.** Use development split, `clips` and `runs`. Each reference clip represents a single speaker turn with a unique id, language, boolean noisy, consent and human_reference both true, text, optional mapped speaker, and four arrays of strings named names, task_ids, dates and actions. Actions are consistently labelled downstream extractions. Each model run contains model, development split, fallback false and results keyed by the same clip ids in an array. Include the predicted text, mapped speaker, the same four predicted arrays, cost_inr and latency_ms for each clip. See `services/api/tests/test_comparison.py` for executable examples.

Word error rate uses Unicode NFC, case folding, punctuation boundaries and word edit distance. Entity accuracy is TP divided by TP + FP + FN with duplicates counted. Speaker error is per labelled turn. Unmeasured ratios remain null. Metrics include downstream action F1, total cost and latency by language and noise condition. No original transcript text is returned. Real audio trials still require consented recordings and human reference labels.

**Development baseline.** Running `eval/run_baselines.py` on the same 90 synthetic cases before and after the rule changes moved the clause-normalized B1 action exact micro F1 from 0.805195 to 0.917647 (78 TP, 8 FP, 6 FN). English scored 0.90625 across 66 cases and Telugu-English scored 0.952381 across 24. The rules were improved using development errors. These numbers measure the normalized action baseline only. They do not establish the full harness target, sealed-set generalization, provider quality or human time savings.
