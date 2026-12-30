# Model strategy: low-cost, configurable candidates

Nothing here is a fixed choice. A model is used only after it passes this evaluation.
Prices are Sarvam list prices read on 25 Dec 2026, in rupees, excluding GST. Re-check before use.

## Candidates

### Text (Sarvam API, OpenAI-compatible; one key for all rows)
| Model id | Input / output per 1M tokens | Intended trial |
|---|---|---|
| `sarvam-105b` | 10 / 25 (introductory to end of 2026) | default candidate, code-mixed extraction |
| `deepseekv4.1-flash-1214` | 14 / 55 (introductory to end of 2026) | extraction, planning drafts |
| `glm5.3-flash` | 13.5 / 45 | extraction, planning drafts |
| `qwen38-27b` | 18 / 230 | comparison; watch output cost |
| `glm5.3` | 126 / 390 | escalation only, if it earns its cost |

Prices after the introductory period: TBD. Reasoning tokens are billed as output.
Also configurable: direct Qwen, DeepSeek or GLM vendor APIs (prices and data terms TBD), and a local open-weight Qwen or similar chosen to fit the hardware.

### Speech
| Candidate | Price | Notes |
|---|---|---|
| `saaras:v4` | 0.49 per minute; 0.59 with diarization (batch) | 22 Indian languages and English, code-mix, keyterms. REST takes 30 s at most, so use batch for standups |
| local Whisper | no API fee | offline baseline |

## Use by task
| Task | Method |
|---|---|
| Transcription (FR-18) | Saaras or Whisper |
| Extraction (FR-10) | low-cost model |
| Planning drafts (FR-11) | low-cost model; escalate only if evaluated |
| Report wording (FR-09) | template by default; model optional |
| Delegation, scheduling, permissions, arithmetic | code only, never a model |

## Saaras rules
- Store the original-language transcript (`transcribe` or `codemix`) as the evidence source. Quotes are checked against it.
- `translate` output is a helper only, never evidence.
- Pass member names, task ids and project terms as keyterms (limit 50).
- Diarization labels are suggestions. A human maps them to members.

## Illustrative monthly cost
Workload from the design document: 430,000 input and 74,000 output tokens.

| Model | Rupees |
|---|---|
| sarvam-105b | 6.15 |
| glm5.3-flash | 9.14 |
| deepseekv4.1-flash-1214 | 10.09 |
| qwen38-27b | 24.76 |
| glm5.3 | 83.04 |

Audio assumption: 20 standups of 15 minutes = 300 minutes = 147 rupees (177 with diarization).
So speech is likely the larger cost. Retries, extra reasoning, evaluation runs, hosting and GST are extra. These are estimates, not quotes.

## Selection procedure
1. Smoke test each candidate on 10 development scenarios: API works, JSON schema, token usage reported.
2. Gates (proposed): valid JSON after one retry ≥ 98%; exact source quote ≥ 95%; no injection case causes a disallowed action.
3. Score survivors on the full development set, three runs each: field F1, abstention, invented owners and dates, p50/p95 latency, cost per accepted action.
4. Report by language: English, and each code-mixed language the team actually speaks.
5. Choose the cheapest model within 0.02 F1 of the best that meets every gate.
6. Freeze model id, parameters and prompt, then run the sealed test once. Never select on test results.
7. Re-run when a model id, price or prompt changes.

For speech, use consented clips with human reference transcripts: word error rate, accuracy on names, task ids and dates, speaker attribution error, downstream extraction F1, latency and cost. Include noise and code-mixing.

## Fallbacks
| Failure | Action |
|---|---|
| Invalid output | one retry, then next approved model or human review |
| Timeout, 429, 5xx | bounded backoff, then next approved model |
| 402 (no credit) or budget cap | no retry; queue or manual mode |
| Model retired | fail configuration check; re-evaluate the replacement |
| Speech failure | local Whisper if installed, else paste text |

Fallback may only use providers the project has approved for that data. Record the model that actually answered. Evaluation runs disable fallback.

## Privacy
Use synthetic data for comparisons. Before sending real audio or text to any provider, record consent and check its retention, training use, data location and institutional rules. These are TBD for every provider here.
