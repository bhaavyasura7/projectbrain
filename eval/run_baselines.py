"""Deterministic offline evaluation runner for B06/B24 baselines and ablations.

Runs ONLY local rule baselines (`B0`, `B1`), coordinated delegation (`B2` vs greedy),
and dependency impact forecasting on synthetic fixtures. Never calls paid providers.
"""
from __future__ import annotations

import argparse
from collections import Counter
from decimal import Decimal
import json
from pathlib import Path
import sys
import time
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
for candidate in (ROOT / "services" / "api", Path("/app"), Path.cwd()):
    if (candidate / "projectbrain").is_dir() and str(candidate) not in sys.path:
        sys.path.insert(0, str(candidate))

from projectbrain.evaluation import score, validate_cases  # noqa: E402
from projectbrain.extraction import METHOD, process_segments  # noqa: E402
from projectbrain.monitoring import schedule as monitor_schedule  # noqa: E402
from projectbrain.scheduling import optimize  # noqa: E402
from projectbrain.sources import LINE, segments as split_segments  # noqa: E402


def _strip_prefix(quote: str) -> str:
    match = LINE.fullmatch(quote)
    body = match.group(4).strip() if match else ""
    return body or quote


def run_extraction_baselines(cases: list[dict]) -> dict:
    """Compare B0 manual abstain, B1 verbatim-line rules, and B1 clause-normalized rules."""
    validate_cases(cases)
    b0_results, b1_raw_results, b1_clause_results = [], [], []
    by_category = Counter()

    for case in cases:
        by_category[case.get("category", "uncategorized")] += 1
        b0_results.append({
            "case_id": case["id"],
            "status": "complete",
            "candidates": [],
            "abstain_reason": "B0 manual review required",
            "latency_ms": 0.1,
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_inr": 0.0,
        })

        src = SimpleNamespace(
            key=case["source_ref"],
            revision=1,
            text=case["transcript"],
            date=case.get("date", "2026-12-15"),
        )
        segs = [SimpleNamespace(**seg) for seg in split_segments(case["transcript"])]
        tasks = case.get("tasks", [])
        started = time.perf_counter()
        rows, _, _, abstain = process_segments(src, segs, tasks)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)

        raw_candidates = []
        clause_candidates = []
        for row in rows:
            raw_item = {
                "kind": row["kind"],
                "source_ref": case["source_ref"],
                "quote": row["quote"],
            }
            if row.get("due"):
                raw_item["date"] = row["due"]
            if row.get("condition"):
                raw_item["condition"] = row["condition"]
            raw_candidates.append(raw_item)

            clause_quote = _strip_prefix(row["quote"])
            if clause_quote in case["transcript"]:
                clause_item = {**raw_item, "quote": clause_quote}
                clause_candidates.append(clause_item)

        reason = abstain or (None if raw_candidates else "No deterministic rule match")
        b1_raw_results.append({
            "case_id": case["id"],
            "status": "complete",
            "candidates": raw_candidates,
            "abstain_reason": None if raw_candidates else reason,
            "latency_ms": elapsed_ms,
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_inr": 0.0,
        })
        b1_clause_results.append({
            "case_id": case["id"],
            "status": "complete",
            "candidates": clause_candidates,
            "abstain_reason": None if clause_candidates else reason,
            "latency_ms": elapsed_ms,
            "input_tokens": 0,
            "output_tokens": 0,
            "cost_inr": 0.0,
        })

    def doc(run_id: str, model: str, method: str, results: list[dict]) -> dict:
        return {
            "split": "development",
            "run_id": run_id,
            "model": model,
            "prompt_version": "none",
            "method": method,
            "results": results,
        }

    b0_report = score(cases, doc("b0-manual", "manual-only", "b0-empty", b0_results))
    b1_raw_report = score(cases, doc("b1-rules-raw", "deterministic", METHOD, b1_raw_results))
    b1_clause_report = score(cases, doc("b1-rules-clause", "deterministic", f"{METHOD}+clause", b1_clause_results))

    projects = sorted({c.get("project", "default") for c in cases})
    by_project = {}
    for proj in projects:
        subset_ids = {c["id"] for c in cases if c.get("project", "default") == proj}
        sub_cases = [c for c in cases if c["id"] in subset_ids]
        sub_rows = [r for r in b1_clause_results if r["case_id"] in subset_ids]
        sub_score = score(sub_cases, doc(f"b1-{proj}", "deterministic", f"{METHOD}+clause", sub_rows))
        by_project[proj] = {
            "cases": sub_score["case_count"],
            "actions": sub_score["action_exact_micro"],
            "exact_source_quote_rate": sub_score["exact_source_quote_rate"],
            "abstention": sub_score["abstention"],
        }

    return {
        "case_count": len(cases),
        "categories": dict(sorted(by_category.items())),
        "comparators": {
            "B0_manual_abstain": _compact_score(b0_report),
            "B1_rules_verbatim_line": _compact_score(b1_raw_report),
            "B1_rules_clause_normalized": _compact_score(b1_clause_report),
        },
        "B1_clause_by_project": by_project,
    }


def _compact_score(report: dict) -> dict:
    return {
        "run": report["run"],
        "action_exact_micro": report["action_exact_micro"],
        "field_micro": report["field_micro"],
        "exact_source_quote_rate": report["exact_source_quote_rate"],
        "abstention": report["abstention"],
        "by_language": report["by_language"],
        "latency_ms": report["measurements"]["latency_ms"],
    }


def run_delegation_benchmark() -> dict:
    """Compare B1 greedy width=1 vs B2 coordinated optimization on synthetic capacity puzzles."""
    def job(key: str, hours: float, priority: str = "Medium", start: str = "2027-01-04", due: str = "2027-01-06"):
        return {
            "id": key,
            "hours": hours,
            "priority": priority,
            "start": start,
            "date": due,
            "deps": [],
            "owner": "",
            "status": "Backlog",
            "revision": 1,
        }

    scenarios = [
        # Knapsack packing: greedy picks 8h first instead of 4h + 4h
        (
            "knapsack-count",
            [(job("T1", 8, "Medium"), ["a"]), (job("T2", 4, "Medium"), ["a"]), (job("T3", 4, "Medium"), ["a"])],
            {"a": Decimal(8)},
        ),
        # Scarce specialist skill preservation
        (
            "scarce-skill",
            [
                (job("T1", 6, "High"), ["a", "b"]),
                (job("T2", 6, "High"), ["a"]),
                (job("T3", 4, "Low"), ["b"]),
            ],
            {"a": Decimal(6), "b": Decimal(6)},
        ),
        # High priority vs earlier Low priority task
        (
            "priority-packing",
            [
                (job("T1", 6, "Low", "2027-01-04", "2027-01-04"), ["a"]),
                (job("T2", 6, "High", "2027-01-04", "2027-01-04"), ["a"]),
            ],
            {"a": Decimal(6)},
        ),
        # Load balancing across equally free developers
        (
            "balanced-utilisation",
            [(job("T1", 4, "High"), ["a", "b"]), (job("T2", 4, "High"), ["a", "b"])],
            {"a": Decimal(8), "b": Decimal(8)},
        ),
        # Mixed overlap window on same day prevents overload (>8h/day)
        (
            "daily-window-cap",
            [
                (job("T1", 5, "High", "2027-01-04", "2027-01-04"), ["a"]),
                (job("T2", 5, "Medium", "2027-01-04", "2027-01-04"), ["a"]),
                (job("T3", 5, "Medium", "2027-01-05", "2027-01-05"), ["a"]),
            ],
            {"a": Decimal(16)},
        ),
    ]

    greedy_assigned = 0
    opt_assigned = 0
    greedy_high = 0
    opt_high = 0
    complete_proofs = 0
    details = []

    for name, jobs, totals in scenarios:
        booked = {m: () for m in totals}
        tasks_map = {t["id"]: t for t, _ in jobs}
        chosen, greedy, complete = optimize(jobs, totals, totals, booked)
        g_map = dict(greedy)
        o_map = dict(chosen)
        greedy_assigned += len(g_map)
        opt_assigned += len(o_map)
        greedy_high += sum(tasks_map[k]["priority"] == "High" for k in g_map)
        opt_high += sum(tasks_map[k]["priority"] == "High" for k in o_map)
        complete_proofs += int(complete)
        details.append({
            "scenario": name,
            "tasks": len(jobs),
            "greedy_assigned": len(g_map),
            "optimized_assigned": len(o_map),
            "complete_search": complete,
        })

    return {
        "scenarios": len(scenarios),
        "B1_greedy": {"assigned_total": greedy_assigned, "high_priority_assigned": greedy_high},
        "B2_optimize": {
            "assigned_total": opt_assigned,
            "high_priority_assigned": opt_high,
            "complete_proofs": complete_proofs,
        },
        "details": details,
    }


def run_monitoring_benchmark() -> dict:
    """Evaluate deterministic dependency impact & unknown propagation scenarios."""
    cases = [
        {
            "name": "chain-slip-and-done-stop",
            "tasks": {
                "T1": {"status": "In progress", "start": "2027-01-04", "date": "2027-01-04", "hours": 8, "deps": [], "revision": 1, "owner": "u1"},
                "T2": {"status": "Backlog", "start": "2027-01-05", "date": "2027-01-05", "hours": 8, "deps": ["T1"], "revision": 1, "owner": "u2"},
                "T3": {"status": "Done", "start": "2027-01-06", "date": "2027-01-06", "hours": 8, "deps": ["T2"], "revision": 1, "owner": ""},
            },
            "root": "T1",
            "due": "2027-01-06",
            "expected_t2_finish": "2027-01-07",
            "expected_t3_finish": "2027-01-06",
        },
        {
            "name": "unknown-duration-propagates-unknown",
            "tasks": {
                "T1": {"status": "Backlog", "start": "2027-01-04", "date": "2027-01-04", "hours": None, "deps": [], "revision": 1, "owner": ""},
                "T2": {"status": "Backlog", "start": "2027-01-05", "date": "2027-01-05", "hours": 8, "deps": ["T1"], "revision": 1, "owner": "u1"},
            },
            "root": None,
            "due": None,
            "expected_t2_finish": "",
        },
    ]

    passed = 0
    for c in cases:
        finish, _ = monitor_schedule(c["tasks"], root=c["root"], due=c["due"])
        ok = finish["T2"] == c["expected_t2_finish"]
        if "expected_t3_finish" in c:
            ok = ok and finish["T3"] == c["expected_t3_finish"]
        passed += int(ok)
    return {"scenarios": len(cases), "passed": passed}


def build_report(cases_path: Path) -> dict:
    cases = json.loads(cases_path.read_text(encoding="utf-8"))
    return {
        "scope": "development_offline_baselines",
        "cases_file": str(cases_path),
        "extraction": run_extraction_baselines(cases),
        "delegation": run_delegation_benchmark(),
        "monitoring": run_monitoring_benchmark(),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cases", type=Path, default=ROOT / "eval" / "dev" / "scenarios.json")
    parser.add_argument("--out", type=Path, default=None)
    args = parser.parse_args(argv)
    report = build_report(args.cases)
    text = json.dumps(report, ensure_ascii=False, indent=2, allow_nan=False)
    if args.out:
        args.out.write_text(text + "\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    main()
