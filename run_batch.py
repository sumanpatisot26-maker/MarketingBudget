#!/usr/bin/env python3
"""Batch runner for all 30 marketing budget review requests."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from agent.marketing_agent import MarketingBudgetAgent
from eval.evaluator import evaluate_batch


def run_batch(
    data_dir: Path | None = None,
    outputs_dir: Path | None = None,
    use_llm: bool = True,
) -> dict:
    root_dir = Path(__file__).resolve().parent
    data_path = data_dir or (root_dir / "data")
    out_path = outputs_dir or (root_dir / "outputs")
    out_path.mkdir(parents=True, exist_ok=True)

    requests = json.loads((data_path / "marketing_requests.json").read_text(encoding="utf-8"))
    agent = MarketingBudgetAgent(data_dir=data_path, env_path=root_dir / ".env")

    results = [agent.review_request(req, use_llm=use_llm) for req in requests]
    eval_report = evaluate_batch(results, requests)
    eval_by_req = {e["request_id"]: e for e in eval_report["evaluations"]}

    csv_path = out_path / "submission.csv"
    fieldnames = [
        "request_id",
        "campaign_id",
        "client_name",
        "campaign_name",
        "objective",
        "total_budget",
        "allocated_budget",
        "unallocated_budget",
        "ad_allocations",
        "market_allocations",
        "blocked_ads",
        "pending_ads",
        "superseded_ads",
        "comparisons",
        "creative_recommendations",
        "evidence_to_change_plan",
        "eval_passed",
        "eval_score",
        "mode",
    ]
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for res in results:
            ev = eval_by_req[res["request_id"]]
            writer.writerow(
                {
                    "request_id": res["request_id"],
                    "campaign_id": res["campaign_id"],
                    "client_name": res["client_name"],
                    "campaign_name": res["campaign_name"],
                    "objective": res["objective"],
                    "total_budget": res["total_budget"],
                    "allocated_budget": res["allocated_budget"],
                    "unallocated_budget": res["unallocated_budget"],
                    "ad_allocations": json.dumps(res["ad_allocations"]),
                    "market_allocations": json.dumps(res["market_allocations"]),
                    "blocked_ads": json.dumps(res["blocked_ads"]),
                    "pending_ads": json.dumps(res["pending_ads"]),
                    "superseded_ads": json.dumps(res["superseded_ads"]),
                    "comparisons": " | ".join(res["comparisons"]),
                    "creative_recommendations": " | ".join(res["creative_recommendations"]),
                    "evidence_to_change_plan": " | ".join(res["evidence_to_change_plan"]),
                    "eval_passed": ev["passed"],
                    "eval_score": ev["score"],
                    "mode": res["mode"],
                }
            )

    full_report = {
        "summary": {
            "total_requests": eval_report["total_requests"],
            "passed_requests": eval_report["passed_requests"],
            "pass_rate": eval_report["pass_rate"],
            "validation_requests": eval_report["validation_requests"],
            "validation_passed": eval_report["validation_passed"],
            "pillar_pass_counts": eval_report["pillar_pass_counts"],
        },
        "evaluations": eval_report["evaluations"],
        "results": results,
    }
    report_path = out_path / "eval_report.json"
    report_path.write_text(json.dumps(full_report, indent=2), encoding="utf-8")

    mode_counts: dict[str, int] = {}
    for res in results:
        mode_counts[res["mode"]] = mode_counts.get(res["mode"], 0) + 1

    print(
        f"Batch complete: {eval_report['passed_requests']}/{eval_report['total_requests']} passed "
        f"({eval_report['pass_rate']:.1%}). Modes: {json.dumps(mode_counts)}"
    )
    print(f"Exported: {csv_path}")
    print(f"Exported: {report_path}")
    return full_report


if __name__ == "__main__":
    run_batch()
