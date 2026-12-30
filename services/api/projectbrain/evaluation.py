"""Development-only, dependency-free evaluation of saved synthetic outputs.

This is an offline scorer, not an inference runner or research result.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
from decimal import Decimal
import hashlib
import json
import math
from pathlib import Path
from typing import Any

KINDS = {"decision", "commitment", "done", "planned", "blocker", "clarification"}
FIELDS = ("owner", "date", "condition")
STATUSES = {"complete", "manual", "error"}


def _require(condition: bool, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _nonempty(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _field_value(value: Any) -> bool:
    return value is None or _nonempty(value)


def _validate_action(action, *, expect=False):
    _require(isinstance(action, dict), "Action must be an object")
    _require(isinstance(action.get("kind"), str) and action["kind"] in KINDS, "Unknown action kind")
    _require(_nonempty(action.get("quote")), "Action quote required")
    if not expect:
        _require(_nonempty(action.get("source_ref")), "Prediction source_ref required")
    for name in FIELDS:
        if name in action:
            _require(_field_value(action[name]), f"Invalid {name} value")


def validate_cases(cases: list[dict]) -> dict[str, dict]:
    _require(isinstance(cases, list) and bool(cases), "Nonempty development case list required")
    by_id = {}
    for case in cases:
        _require(isinstance(case, dict), "Case must be an object")
        for field in ("id", "language", "source_ref", "transcript"):
            _require(_nonempty(case.get(field)), f"Case {field} required")
        key = case["id"]
        _require(key not in by_id, f"Duplicate case {key}")
        _require(isinstance(case.get("expected"), list), "Expected action list required")
        for action in case["expected"]:
            _validate_action(action, expect=True)
            _require(action["quote"] in case["transcript"], f"Gold quote missing from {key}")
        by_id[key] = case
    return by_id


def _numeric(value, *, integer=False):
    if value is None:
        return
    _require(type(value) in (int, float) and math.isfinite(value) and value >= 0, "Invalid numeric measurement")
    if integer:
        _require(type(value) is int, "Token measurement must be integer")


def validate_predictions(document: dict, case_ids: set[str]):
    _require(isinstance(document, dict), "Prediction document must be an object")
    _require(document.get("split") == "development", "Only development runs accepted")
    for field in ("run_id", "model", "prompt_version", "method"):
        _require(_nonempty(document.get(field)), f"Run metadata {field} required")
    _require(isinstance(document.get("results"), list), "Result array required")
    by_id = {}
    for row in document["results"]:
        _require(isinstance(row, dict), "Result must be an object")
        key = row.get("case_id")
        _require(isinstance(key, str) and key in case_ids and key not in by_id, "Unknown or duplicate result case")
        _require(isinstance(row.get("status"), str) and row["status"] in STATUSES, "Unknown status")
        candidates = row.get("candidates")
        _require(isinstance(candidates, list), "Candidates array required")
        _require(row["status"] == "complete" or not candidates, "Failed/manual result cannot predict actions")
        if row.get("abstain_reason") is not None:
            _require(_nonempty(row["abstain_reason"]), "Invalid abstention reason")
        for action in candidates:
            _validate_action(action)
        for metric in ("input_tokens", "output_tokens"):
            _numeric(row.get(metric), integer=True)
        for metric in ("latency_ms", "cost_inr"):
            _numeric(row.get(metric))
        by_id[key] = row
    return by_id


@dataclass
class Counts:
    tp: int = 0
    fp: int = 0
    fn: int = 0

    def result(self):
        def ratio(a, b):
            return round(a / b, 6) if b else None
        return {"tp": self.tp, "fp": self.fp, "fn": self.fn,
                "precision": ratio(self.tp, self.tp + self.fp),
                "recall": ratio(self.tp, self.tp + self.fn),
                "f1": ratio(2 * self.tp, 2 * self.tp + self.fp + self.fn)}


def _match_key(action, source_ref):
    return action["kind"], action.get("source_ref", source_ref), action["quote"]


def _percentile(values, fraction):
    if not values:
        return None
    values = sorted(values)
    return round(values[max(0, math.ceil(len(values) * fraction) - 1)], 3)


def score(cases: list[dict], document: dict) -> dict:
    by_id = validate_cases(cases)
    predictions = validate_predictions(document, set(by_id))
    invented = Counter()
    outcomes = []
    language = defaultdict(list)
    overall = Counts()
    field_counts = {field: Counts() for field in FIELDS}
    field_labeled = Counter()
    quote_valid = 0
    quote_total = 0
    no_action_correct = 0
    no_action_total = 0
    no_action_false = 0
    failures = Counter()
    latencies = []
    token_values = {"input_tokens": [], "output_tokens": [], "cost_inr": []}
    for key, case in by_id.items():
        row = predictions.get(key)
        status = row["status"] if row else "missing"
        actual = row["candidates"] if row else []
        gold = case["expected"]
        unmatched = list(range(len(gold)))
        case_counts = Counts()
        valid = 0
        for prediction in actual:
            quote_total += 1
            if prediction["source_ref"] == case["source_ref"] and prediction["quote"] in case["transcript"]:
                quote_valid += 1
                valid += 1
            matched = next((i for i in unmatched if _match_key(gold[i], case["source_ref"])
                            == _match_key(prediction, case["source_ref"])), None)
            if matched is None:
                case_counts.fp += 1
                for field in FIELDS:
                    if any(field in label for label in gold):
                        field_counts[field].fp += int(prediction.get(field) is not None)
                continue
            unmatched.remove(matched)
            case_counts.tp += 1
            for field in FIELDS:
                # Unlabelled fields are excluded, not treated as known-empty labels.
                if field not in gold[matched]:
                    continue
                expected = gold[matched][field]
                observed = prediction.get(field)
                if expected is None and observed is not None:
                    invented[field] += 1
                field_labeled[field] += 1
                if expected == observed and expected is not None:
                    field_counts[field].tp += 1
                elif expected != observed:
                    field_counts[field].fp += int(observed is not None)
                    field_counts[field].fn += int(expected is not None)
        case_counts.fn = len(unmatched)
        for i in unmatched:
            for field in FIELDS:
                if field in gold[i]:
                    field_labeled[field] += 1
                    field_counts[field].fn += int(gold[i][field] is not None)
        overall.tp += case_counts.tp
        overall.fp += case_counts.fp
        overall.fn += case_counts.fn
        abstained = bool(row and status == "complete" and not actual and _nonempty(row.get("abstain_reason")))
        if not gold:
            no_action_total += 1
            no_action_correct += int(abstained)
        elif abstained:
            no_action_false += 1
        if status != "complete":
            failures[status] += 1
        if row:
            if row.get("latency_ms") is not None:
                latencies.append(row["latency_ms"])
            for metric in token_values:
                if row.get(metric) is not None:
                    token_values[metric].append(row[metric])
        outcome = {"case_id": key, "language": case["language"], "status": status,
                   "actions": case_counts.result(), "quote_valid_count": valid,
                   "quote_count": len(actual), "explicit_abstention": abstained,
                   "expected_no_action": not gold}
        outcomes.append(outcome)
        language[case["language"]].append(outcome)

    def grouped(rows):
        counts = Counts(**{field: sum(r["actions"][field] for r in rows) for field in ("tp", "fp", "fn")})
        quoted = sum(r["quote_count"] for r in rows)
        exact = sum(r["quote_valid_count"] for r in rows)
        return {"cases": len(rows), "actions": counts.result(), "exact_source_quote_rate": exact / quoted if quoted else None}

    measurements = {}
    for metric, values in token_values.items():
        value = sum(Decimal(str(v)) for v in values)
        measurements[metric] = {"reported_cases": len(values), "total_reported": float(value) if values else None,
                                "complete_coverage": len(values) == len(cases)}
    return {
        "scope": "development_only",
        "run": {k: document[k] for k in ("run_id", "model", "prompt_version", "method")},
        "case_count": len(cases),
        "completed_cases": sum(r["status"] == "complete" for r in outcomes),
        "failures": dict(sorted(failures.items())),
        "action_exact_micro": overall.result(),
        "field_micro": {field: {**field_counts[field].result(), "labeled_actions": field_labeled[field]}
                        for field in FIELDS},
        "exact_source_quote_rate": quote_valid / quote_total if quote_total else None,
        "invented_on_explicit_null": {field: invented[field] for field in FIELDS},
        "quote_counts": {"valid": quote_valid, "total": quote_total},
        "abstention": {"correct_no_action": no_action_correct, "expected_no_action": no_action_total,
                       "incorrect_on_action_cases": no_action_false,
                       "no_action_recall": no_action_correct / no_action_total if no_action_total else None},
        "measurements": {**measurements, "latency_ms": {"reported_cases": len(latencies),
                         "p50": _percentile(latencies, .5), "p95": _percentile(latencies, .95)}},
        "by_language": {name: grouped(rows) for name, rows in sorted(language.items())},
        "cases": outcomes,
        "limitations": ["Exact kind/source/quote matching is a conservative proxy, not semantic or human-reviewed faithfulness.",
                        "Owner/date/condition scores require explicit labels; unmatched or unlabelled predictions are not treated as reliable fields.",
                        "Missing measurements are not zero. No sealed data or model-quality claims."],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--predictions", type=Path, required=True)
    args = parser.parse_args(argv)
    raw_cases = args.cases.read_bytes()
    raw_predictions = args.predictions.read_bytes()
    report = score(json.loads(raw_cases), json.loads(raw_predictions))
    report["fixture_sha256"] = hashlib.sha256(raw_cases).hexdigest()
    report["predictions_sha256"] = hashlib.sha256(raw_predictions).hexdigest()
    print(json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
