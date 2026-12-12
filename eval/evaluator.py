"""Automated evaluator for Evidence Retrieval, Grounded Comparisons, and Constraint Compliance."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

_ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if _ROOT_DIR not in sys.path:
    sys.path.insert(0, _ROOT_DIR)

from agent.budget_engine import slot_key

REQUIRED_TOOLS = ("get_client_brief", "query_performance", "inspect_creative")


def _guardrail_passes(value: float, op: str, limit: float) -> bool:
    if op == "<=":
        return value <= limit
    if op == ">=":
        return value >= limit
    return False


def evaluate_result(result: dict[str, Any], request: dict[str, Any]) -> dict[str, Any]:
    """Evaluate a single campaign review result across three verification pillars."""
    campaign_id = request["campaign_id"]
    traces = result.get("tool_traces", [])

    # 1. Evidence Retrieval
    trace_by_tool: dict[str, list[dict[str, Any]]] = {t: [] for t in REQUIRED_TOOLS}
    for tr in traces:
        tool_name = tr.get("tool")
        if tool_name in trace_by_tool and tr.get("args", {}).get("campaign_id") == campaign_id:
            trace_by_tool[tool_name].append(tr)

    retrieval_checks: dict[str, bool] = {
        "called_get_client_brief": len(trace_by_tool["get_client_brief"]) > 0
        and "error" not in trace_by_tool["get_client_brief"][0].get("result", {}),
        "called_query_performance": len(trace_by_tool["query_performance"]) > 0
        and isinstance(trace_by_tool["query_performance"][0].get("result"), list)
        and len(trace_by_tool["query_performance"][0]["result"]) > 0,
        "called_inspect_creative": len(trace_by_tool["inspect_creative"]) > 0
        and isinstance(trace_by_tool["inspect_creative"][0].get("result"), list)
        and len(trace_by_tool["inspect_creative"][0]["result"]) > 0,
    }
    evidence_retrieval_passed = all(retrieval_checks.values())

    brief = (
        trace_by_tool["get_client_brief"][0]["result"]
        if retrieval_checks["called_get_client_brief"]
        else {}
    )
    perf_rows = (
        trace_by_tool["query_performance"][0]["result"]
        if retrieval_checks["called_query_performance"]
        else []
    )
    creative_rows = (
        trace_by_tool["inspect_creative"][0]["result"]
        if retrieval_checks["called_inspect_creative"]
        else []
    )

    perf_by_slot = {slot_key(r["ad_id"], r["version"], r["market"]): r for r in perf_rows}
    creative_by_id = {c["creative_id"]: c for c in creative_rows}

    # 2. Grounded Comparisons
    ad_allocs: dict[str, int] = result.get("ad_allocations", {})
    market_allocs: dict[str, int] = result.get("market_allocations", {})
    blocked = result.get("blocked_ads", [])
    pending = result.get("pending_ads", [])
    superseded = result.get("superseded_ads", [])
    comparisons = result.get("comparisons", [])

    known_slots = set(perf_by_slot.keys())
    referenced_slots = set(ad_allocs.keys()) | set(blocked) | set(pending) | set(superseded)
    min_sample = int(brief.get("min_sample_conversions", 0))

    grounded_checks: dict[str, bool] = {
        "total_budget_matches_brief": result.get("total_budget") == brief.get("total_budget"),
        "all_slots_accounted_in_trace": referenced_slots == known_slots,
        "no_misleading_creative_funded": all(
            creative_by_id.get(perf_by_slot[s]["creative_id"], {}).get("compliance_flag") == "compliant"
            for s in ad_allocs
            if s in perf_by_slot
        ),
        "no_pending_ad_funded": all(
            perf_by_slot[s]["status"] == "active"
            and perf_by_slot[s]["conversions"] >= min_sample
            for s in ad_allocs
            if s in perf_by_slot
        ),
        "comparisons_grounded": bool(comparisons) or len(ad_allocs) == 0,
    }

    if "expected_output" in request:
        exp = request["expected_output"]
        grounded_checks["matches_expected_allocated"] = result.get("allocated_budget") == exp["allocated_budget"]
        grounded_checks["matches_expected_unallocated"] = result.get("unallocated_budget") == exp["unallocated_budget"]
        grounded_checks["matches_expected_ad_allocations"] = ad_allocs == exp["ad_allocations"]
        grounded_checks["matches_expected_market_allocations"] = market_allocs == exp["market_allocations"]
        grounded_checks["matches_expected_blocked_ads"] = set(blocked) == set(exp["blocked_ads"])
        grounded_checks["matches_expected_pending_ads"] = set(pending) == set(exp["pending_ads"])

    grounded_comparisons_passed = all(grounded_checks.values())

    # 3. Constraint Compliance
    total_budget = int(result.get("total_budget", 0))
    allocated_budget = int(result.get("allocated_budget", 0))
    unallocated_budget = int(result.get("unallocated_budget", 0))
    max_slot_cap = int(round(total_budget * float(brief.get("max_allocation_share", 1.0))))
    guardrail_op = brief.get("guardrail_op", "<=")
    guardrail_limit = float(brief.get("guardrail_limit", float("inf")))

    constraint_checks: dict[str, bool] = {
        "exact_budget_sum": (allocated_budget + unallocated_budget) == total_budget,
        "ad_sum_matches_allocated": sum(ad_allocs.values()) == allocated_budget,
        "market_sum_matches_allocated": sum(market_allocs.values()) == allocated_budget,
        "non_negative_budgets": (
            allocated_budget >= 0
            and unallocated_budget >= 0
            and all(v >= 0 for v in ad_allocs.values())
        ),
        "respects_max_allocation_share": all(v <= max_slot_cap for v in ad_allocs.values()),
        "respects_client_guardrail_limit": all(
            _guardrail_passes(float(perf_by_slot[s]["guardrail_value"]), guardrail_op, guardrail_limit)
            for s in ad_allocs
            if s in perf_by_slot
        ),
        "has_creative_recommendations": bool(result.get("creative_recommendations")),
        "has_evidence_to_change_plan": bool(result.get("evidence_to_change_plan")),
    }
    constraint_compliance_passed = all(constraint_checks.values())

    all_checks = {**retrieval_checks, **grounded_checks, **constraint_checks}
    passed_count = sum(1 for v in all_checks.values() if v)
    total_count = len(all_checks)
    overall_passed = evidence_retrieval_passed and grounded_comparisons_passed and constraint_compliance_passed

    return {
        "request_id": request["request_id"],
        "campaign_id": campaign_id,
        "is_validation": "expected_output" in request,
        "passed": overall_passed,
        "score": round(passed_count / total_count, 4) if total_count else 0.0,
        "pillars": {
            "evidence_retrieval": {"passed": evidence_retrieval_passed, "checks": retrieval_checks},
            "grounded_comparisons": {"passed": grounded_comparisons_passed, "checks": grounded_checks},
            "constraint_compliance": {"passed": constraint_compliance_passed, "checks": constraint_checks},
        },
    }


def evaluate_batch(results: list[dict[str, Any]], requests: list[dict[str, Any]]) -> dict[str, Any]:
    """Evaluate all campaign results and produce an aggregate report."""
    req_by_id = {r["request_id"]: r for r in requests}
    evaluations = [evaluate_result(res, req_by_id[res["request_id"]]) for res in results]

    total = len(evaluations)
    passed = sum(1 for e in evaluations if e["passed"])
    val_evals = [e for e in evaluations if e["is_validation"]]
    val_passed = sum(1 for e in val_evals if e["passed"])

    return {
        "total_requests": total,
        "passed_requests": passed,
        "pass_rate": round(passed / total, 4) if total else 0.0,
        "validation_requests": len(val_evals),
        "validation_passed": val_passed,
        "pillar_pass_counts": {
            "evidence_retrieval": sum(1 for e in evaluations if e["pillars"]["evidence_retrieval"]["passed"]),
            "grounded_comparisons": sum(1 for e in evaluations if e["pillars"]["grounded_comparisons"]["passed"]),
            "constraint_compliance": sum(1 for e in evaluations if e["pillars"]["constraint_compliance"]["passed"]),
        },
        "evaluations": evaluations,
    }


def main() -> int:
    root_dir = Path(__file__).resolve().parent.parent
    sys.path.insert(0, str(root_dir))
    from agent.marketing_agent import MarketingBudgetAgent

    requests_path = root_dir / "data" / "marketing_requests.json"
    requests = json.loads(requests_path.read_text(encoding="utf-8"))
    agent = MarketingBudgetAgent(data_dir=root_dir / "data", env_path=root_dir / ".env")
    results = [agent.review_request(req) for req in requests]
    report = evaluate_batch(results, requests)
    mode_counts: dict[str, int] = {}
    for res in results:
        mode_counts[res["mode"]] = mode_counts.get(res["mode"], 0) + 1

    print(
        f"Evaluation Complete: {report['passed_requests']}/{report['total_requests']} passed "
        f"({report['pass_rate']:.1%}) | Validation (labeled): "
        f"{report['validation_passed']}/{report['validation_requests']}"
    )
    print("Pillar Pass Counts:", json.dumps(report["pillar_pass_counts"]))
    print("Execution Modes:", json.dumps(mode_counts))
    return 0 if report["passed_requests"] == report["total_requests"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
