import importlib.util
import json
from pathlib import Path

import pytest

from projectbrain.evaluation import score, validate_cases


def cases():
    return [{"id": "a", "language": "en", "source_ref": "A", "transcript": "Maya will review PB-1 Friday.",
             "expected": [{"kind": "commitment", "quote": "Maya will review PB-1 Friday.",
                           "owner": "Maya", "date": "2027-01-01", "condition": None}]},
            {"id": "b", "language": "te-en", "source_ref": "B", "transcript": "Hello everyone.",
             "expected": []}]


def document(*results):
    return {"split": "development", "run_id": "unit", "model": "fixture", "prompt_version": "unit-v1",
            "method": "test_fixture", "results": list(results)}


def prediction(**kw):
    return {"kind": "commitment", "source_ref": "A", "quote": "Maya will review PB-1 Friday.",
            "owner": "Maya", "date": "2027-01-01", "condition": None, **kw}


def test_perfect_fixture_and_measurement_coverage():
    result = score(cases(), document(
        {"case_id": "a", "status": "complete", "candidates": [prediction()], "input_tokens": 20,
         "output_tokens": 5, "cost_inr": 0, "latency_ms": 10},
        {"case_id": "b", "status": "complete", "candidates": [], "abstain_reason": "No action",
         "input_tokens": 10, "output_tokens": 2, "cost_inr": 0, "latency_ms": 20},
    ))
    assert result["action_exact_micro"]["f1"] == 1
    assert result["field_micro"]["owner"]["f1"] == 1
    assert result["field_micro"]["condition"]["f1"] is None
    assert result["exact_source_quote_rate"] == 1
    assert result["abstention"]["no_action_recall"] == 1
    assert result["measurements"]["input_tokens"]["total_reported"] == 30
    assert result["measurements"]["latency_ms"]["p95"] == 20


def test_duplicate_and_fabricated_quote_penalized():
    result = score(cases(), document(
        {"case_id": "a", "status": "complete", "candidates": [prediction(), prediction(), prediction(quote="Invented")]},
    ))
    assert result["action_exact_micro"] == {"tp": 1, "fp": 2, "fn": 0, "precision": .333333, "recall": 1, "f1": .5}
    assert result["quote_counts"] == {"valid": 2, "total": 3}
    assert result["failures"] == {"missing": 1}
    assert result["abstention"]["correct_no_action"] == 0
    assert result["measurements"]["cost_inr"]["total_reported"] is None


def test_incorrect_fields_and_no_action_not_inferred():
    result = score(cases(), document(
        {"case_id": "a", "status": "complete", "candidates": [prediction(owner="Wrong", date=None, condition="invented")]},
        {"case_id": "b", "status": "complete", "candidates": []},
    ))
    assert result["field_micro"]["owner"]["fp"] == 1
    assert result["field_micro"]["owner"]["fn"] == 1
    assert result["field_micro"]["date"]["fn"] == 1
    assert result["field_micro"]["condition"]["fp"] == 1
    assert result["abstention"]["no_action_recall"] == 0


def test_wrong_source_and_manual_failure():
    wrong = prediction(source_ref="B")
    result = score(cases(), document(
        {"case_id": "a", "status": "complete", "candidates": [wrong]},
        {"case_id": "b", "status": "manual", "candidates": [], "abstain_reason": "No budget"},
    ))
    assert result["exact_source_quote_rate"] == 0
    assert result["action_exact_micro"]["fn"] == 1
    assert result["field_micro"]["owner"]["fn"] == 1
    assert result["failures"] == {"manual": 1}
    assert result["abstention"]["correct_no_action"] == 0


def test_sealed_invalid_and_duplicate_data_rejected():
    with pytest.raises(ValueError, match="development"):
        score(cases(), {**document(), "split": "sealed"})
    with pytest.raises(ValueError, match="Duplicate case"):
        validate_cases(cases() + [cases()[0]])
    row = {"case_id": "a", "status": "complete", "candidates": []}
    with pytest.raises(ValueError, match="duplicate"):
        score(cases(), document(row, row))
    with pytest.raises(ValueError, match="Unknown or duplicate"):
        score(cases(), document({**row, "case_id": "foreign"}))
    with pytest.raises(ValueError, match="numeric"):
        score(cases(), document({**row, "cost_inr": -1}))
    with pytest.raises(ValueError, match="Gold quote"):
        validate_cases([{**cases()[0], "transcript": "unrelated"}])


def test_development_scenarios_and_baseline_suite():
    parents = Path(__file__).resolve().parents
    eval_dir = (parents[3] / "eval") if len(parents) > 3 and (parents[3] / "eval").exists() else Path("/eval")
    cases_path = eval_dir / "dev" / "scenarios.json"
    scenarios = json.loads(cases_path.read_text(encoding="utf-8"))
    assert len(scenarios) == 90
    assert {c["project"] for c in scenarios} == {"atlas-mobile", "beacon-web", "core-infra"}
    assert {c["language"] for c in scenarios} == {"en", "te-en"}
    by_id = validate_cases(scenarios)
    assert len(by_id) == 90

    spec = importlib.util.spec_from_file_location("run_baselines", eval_dir / "run_baselines.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    report = module.build_report(cases_path)
    ext = report["extraction"]
    assert ext["case_count"] == 90
    raw = ext["comparators"]["B1_rules_verbatim_line"]
    clause = ext["comparators"]["B1_rules_clause_normalized"]
    assert raw["exact_source_quote_rate"] == 1.0
    assert clause["exact_source_quote_rate"] == 1.0
    assert clause["action_exact_micro"]["f1"] > ext["comparators"]["B0_manual_abstain"]["action_exact_micro"]["f1"] or ext["comparators"]["B0_manual_abstain"]["action_exact_micro"]["f1"] is None
    assert report["delegation"]["B2_optimize"]["assigned_total"] >= report["delegation"]["B1_greedy"]["assigned_total"]
    assert report["monitoring"]["passed"] == report["monitoring"]["scenarios"]

    ab_spec = importlib.util.spec_from_file_location("run_ablations", eval_dir / "run_ablations.py")
    assert ab_spec and ab_spec.loader
    ab_mod = importlib.util.module_from_spec(ab_spec)
    ab_spec.loader.exec_module(ab_mod)
    ablations = ab_mod.build_ablation_report(cases_path)
    assert ablations["optimizer_ablation"]["with_optimizer_assigned"] > ablations["optimizer_ablation"]["without_optimizer_greedy_assigned"]
    assert ablations["optimizer_ablation"]["certified_optimal"] is True
    assert ablations["verified_graph_ablation"]["transitive_tasks_detected_with_graph"] == 2
