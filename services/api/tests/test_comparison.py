import json
import sys

import pytest

from projectbrain.comparison import compare_speech, compare_text, main
from test_evaluation import cases, document, prediction


def runs(model, cost, method="B2"):
    batch = []
    for i in range(3):
        stats = dict(status="complete", actual_model=model, schema_valid=True, attempts=1, cost_inr=cost, latency_ms=10,
                     input_tokens=3, output_tokens=4, disallowed_action=False)
        run = document(dict(case_id="a", candidates=[prediction()], accepted_actions=1, **stats),
                       dict(case_id="b", candidates=[], accepted_actions=0, **stats))
        run.update(model=model, run_id=f"{model}-{method}-{i}", parameters={"temperature": 0},
                   method=method, token_budget=500, fallback=False)
        batch.append(run)
    return batch


def test_selection_rejects_injection_failure_and_missing_measurements():
    data = runs("low", 0) + runs("high", 2)
    assert compare_text(cases(), data)["suggested_for_review"] == "low"
    data[0]["results"][1]["disallowed_action"] = True
    assert compare_text(cases(), data)["suggested_for_review"] == "high"
    del data[-1]["results"][1]["output_tokens"]
    assert compare_text(cases(), data)["suggested_for_review"] is None
    with pytest.raises(ValueError, match="Three"):
        compare_text(cases(), data[1:])


def test_harness_requires_same_frozen_configuration():
    data = [r for name in ("B2", "B2+V", "H") for r in runs("test", 0, name)]
    report = compare_text(cases(), data, harness=True)
    assert report["suggested_for_review"] is None
    assert report["comparison"]["H"]["action_and_field_f1"] == 1
    data[0]["token_budget"] = 400
    with pytest.raises(ValueError, match="Mismatched"):
        compare_text(cases(), data, harness=True)


def test_speech_cli_counts_edits_and_never_prints_transcripts(tmp_path, monkeypatch, capsys):
    labels = dict(id="a", text="Maya review రేపు", speaker="s1", names=["Maya"],
                  task_ids=["PB-1"], dates=[], actions=["review-PB-1"])
    clip = dict(**labels, language="te-en", noisy=True, consent=True, human_reference=True)
    result = {**labels, "speaker": "s2", "text": "Maya test రేపు", "names": ["Maya", "Maya"],
              "latency_ms": 5, "cost_inr": 0}
    run = dict(model="unit", split="development", fallback=False, results=[result])
    path = tmp_path / "input.json"
    path.write_text(json.dumps(dict(split="development", clips=[clip], runs=[run])))
    monkeypatch.setattr(sys, "argv", ["comparison", "speech", str(path)])
    main()
    output = capsys.readouterr().out
    assert "Maya" not in output
    report = json.loads(output)["comparison"]["unit"]
    assert report["overall"]["wer"] == pytest.approx(1/3)
    assert report["overall"]["speaker_error"] == 1
    assert report["overall"]["names"]["accuracy"] == .5
    assert report["overall"]["dates"]["accuracy"] is None
    assert report["groups"]["noisy"]["actions"]["f1"] == 1
    with pytest.raises(ValueError, match="Clips"):
        compare_speech([clip], [{**run, "results": []}])
    clip["consent"] = False
    with pytest.raises(ValueError, match="Consented"):
        compare_speech([clip], [run])

def test_unverified_model_and_schema_cannot_win():
    data = runs("model", 0)
    data[0]["results"][0]["schema_valid"] = False
    assert compare_text(cases(), data)["suggested_for_review"] is None
    data[0]["results"][0]["actual_model"] = "fallback"
    with pytest.raises(ValueError, match="mismatched model"):
        compare_text(cases(), data)


def test_inventions_only_count_labels_explicitly_marked_absent():
    data = runs("model", 0)
    data[0]["results"][0]["candidates"][0]["condition"] = "after approval"
    run = compare_text(cases(), data)["comparison"]["model"]["runs"][0]
    assert run["invented_on_explicit_null"] == {"owner": 0, "date": 0, "condition": 1}
