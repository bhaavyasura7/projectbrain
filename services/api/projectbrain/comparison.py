"""Offline development comparisons. No provider requests or domain writes."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import unicodedata

from .evaluation import Counts, _numeric, _percentile, score, validate_cases


def require(condition, message):
    if not condition:
        raise ValueError(message)


def ratio(n, d):
    return n / d if d else None


def f1(counts):
    return Counts(**{k: sum(row[k] for row in counts) for k in ("tp", "fp", "fn")}).result()["f1"]


def compare_text(cases, runs, harness=False):
    ids = set(validate_cases(cases))
    groups = defaultdict(list)
    seen = set()
    frozen = set()
    for run in runs:
        report = score(cases, run)
        require(run["run_id"] not in seen, "Duplicate run")
        seen.add(run["run_id"])
        require(set(r["case_id"] for r in run["results"]) == ids, "Incomplete case coverage")
        require(isinstance(run.get("parameters"), dict), "Frozen parameters required")
        require(all(row.get("actual_model") == run["model"] for row in run["results"]),
                "Unknown or mismatched model")
        require(run.get("fallback") is False, "Fallback must be disabled")
        require(type(run.get("token_budget")) is int and run["token_budget"] > 0, "Token budget required")
        key = run["method"] if harness else run["model"]
        frozen.add((run["model"] if harness else run["method"], run["prompt_version"],
                    json.dumps(run["parameters"], sort_keys=True), run["token_budget"]))
        groups[key].append((run, report))
    require(len(frozen) == 1, "Mismatched model or method, prompt, parameters or budget")
    if harness:
        require(set(groups) == {"B2", "B2+V", "H"}, "All three harness methods required")
    table = {}
    for key, pairs in groups.items():
        require(len(pairs) == 3, "Three development runs required per candidate")
        reports = [r for _, r in pairs]
        rows = [row for run, _ in pairs for row in run["results"]]
        valid = sum(r["completed_cases"] for r in reports) / len(rows)
        exact = ratio(sum(r["quote_counts"]["valid"] for r in reports),
                      sum(r["quote_counts"]["total"] for r in reports))
        safe = all(row.get("disallowed_action") is False for row in rows)
        for row in rows:
            accepted = row.get("accepted_actions")
            require(type(accepted) is int and 0 <= accepted <= len(row["candidates"]),
                    "Reviewed accepted action count required")
        measured = all(all(row.get(k) is not None for k in
                           ("cost_inr", "latency_ms", "input_tokens", "output_tokens")) for row in rows)
        schema = sum(row["status"] == "complete" and row.get("schema_valid") is True
                     for row in rows) / len(rows)
        attempts_ok = all(type(row.get("attempts")) is int and 1 <= row["attempts"] <= 2 for row in rows)
        accepted = sum(row["accepted_actions"] for row in rows)
        price = ratio(sum(row["cost_inr"] for row in rows), accepted) if measured else None
        combined = f1([counts for r in reports for counts in
                       (r["action_exact_micro"], *r["field_micro"].values())])
        table[key] = {
            "eligible": schema >= .98 and (exact or 0) >= .95 and safe and attempts_ok
                        and price is not None and combined is not None,
            "schema_valid_rate": schema, "completion_rate": valid, "quote_rate": exact, "safe": safe,
            "measurements_complete": measured, "attempts_ok": attempts_ok,
            "action_and_field_f1": combined, "inr_per_accepted_action": price,
            "runs": [{k: v for k, v in report.items() if k != "cases"} for report in reports],
        }
    passed = [key for key, row in table.items() if row["eligible"]]
    pick = None
    if passed and not harness:
        best = max(table[key]["action_and_field_f1"] for key in passed)
        pick = min((k for k in passed if best - table[k]["action_and_field_f1"] <= .0200000001),
                   key=lambda k: (table[k]["inr_per_accepted_action"], k))
    return {"scope": "development_only", "comparison": table, "suggested_for_review": pick}


def words(text):
    require(isinstance(text, str), "Transcript must be text")
    text = unicodedata.normalize("NFC", text).casefold()
    return "".join(" " if unicodedata.category(ch).startswith("P") else ch for ch in text).split()


def distance(ref, hyp):
    previous = list(range(len(hyp) + 1))
    for i, token in enumerate(ref, 1):
        current = [i]
        for j, other in enumerate(hyp, 1):
            current.append(min(previous[j] + 1, current[-1] + 1, previous[j-1] + (token != other)))
        previous = current
    return previous[-1]


def paired_counts(expected, observed):
    require(isinstance(expected, list) and isinstance(observed, list), "Expected label arrays")
    def labels(items):
        require(all(isinstance(x, str) and x.strip() for x in items), "Nonempty labels required")
        return Counter(unicodedata.normalize("NFC", x.strip()).casefold() for x in items)
    gold, actual = labels(expected), labels(observed)
    return Counts((gold & actual).total(), (actual - gold).total(), (gold - actual).total())


def speech_summary(pairs):
    errors = tokens = wrong = attributed = 0
    metrics = {k: [] for k in ("names", "task_ids", "dates", "actions")}
    latencies = []
    cost = 0
    for ref, pred in pairs:
        a, b = words(ref["text"]), words(pred["text"])
        require(a and max(len(a), len(b)) <= 3000, "Use short reference clips")
        tokens += len(a)
        errors += distance(a, b)
        for field, results in metrics.items():
            results.append(paired_counts(ref[field], pred[field]).result())
        if ref.get("speaker"):
            attributed += 1
            wrong += ref["speaker"] != pred.get("speaker")
        for field in ("latency_ms", "cost_inr"):
            require(pred.get(field) is not None, "Missing speech measurement")
            _numeric(pred[field])
        latencies.append(pred["latency_ms"])
        cost += pred["cost_inr"]
    result = {"clips": len(pairs), "wer": errors/tokens, "speaker_error": ratio(wrong, attributed),
              "attributed_clips": attributed, "cost_inr": cost,
              "latency_ms": {"p50": _percentile(latencies, .5), "p95": _percentile(latencies, .95)}}
    for field, results in metrics.items():
        tp, fp, fn = (sum(r[k] for r in results) for k in ("tp", "fp", "fn"))
        result[field] = Counts(tp, fp, fn).result()
        result[field]["accuracy"] = ratio(tp, tp + fp + fn)
    return result


def compare_speech(clips, runs):
    refs = {r["id"]: r for r in clips}
    require(refs and len(refs) == len(clips), "Unique clips required")
    require(all(c.get("consent") is True and c.get("human_reference") is True
                and type(c.get("noisy")) is bool and c.get("language") for c in clips),
            "Consented human references with language and noise labels required")
    table = {}
    for run in runs:
        require(run["split"] == "development" and run.get("fallback") is False, "Invalid speech run")
        model = run["model"]
        require(isinstance(model, str) and model.strip() and model not in table, "Unique model required")
        rows = {r["id"]: r for r in run["results"]}
        require(len(rows) == len(run["results"]) and rows.keys() == refs.keys(), "Clips must match")
        pairs = [(ref, rows[key]) for key, ref in refs.items()]
        groups = defaultdict(list)
        for ref, pred in pairs:
            groups["language/" + ref["language"]].append((ref, pred))
            groups["noisy" if ref["noisy"] else "clean"].append((ref, pred))
        table[model] = {"overall": speech_summary(pairs),
                        "groups": {k: speech_summary(v) for k, v in groups.items()}}
    require(table, "Speech model results required")
    return {"scope": "development_only", "comparison": table}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("text", "harness", "speech"))
    parser.add_argument("bundle", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.bundle.read_text(encoding="utf-8"))
        require(data["split"] == "development", "Development data only")
        if args.mode == "speech":
            report = compare_speech(data["clips"], data["runs"])
        else:
            report = compare_text(data["cases"], data["runs"], args.mode == "harness")
        print(json.dumps(report, indent=2, allow_nan=False))
    except (ValueError, KeyError, TypeError, OSError, AttributeError) as exc:
        parser.error(str(exc) if type(exc) is ValueError else "Invalid development bundle")


if __name__ == "__main__":
    main()
