"""Deterministic guardrail enforcement, version comparison, and budget allocation engine."""

from __future__ import annotations

from collections import defaultdict
from typing import Any


def slot_key(ad_id: str, version: str, market: str) -> str:
    return f"{ad_id} ({version}) @ {market}"


def _format_metric(metric_name: str, value: float) -> str:
    if metric_name.endswith("_rate"):
        return f"{value:.1%}"
    if metric_name.startswith("cost_") or metric_name == "cpa":
        return f"${value:.2f}"
    if float(value).is_integer():
        return f"{int(value):,}"
    return f"{value:.2f}"


def _guardrail_passes(value: float, op: str, limit: float) -> bool:
    if op == "<=":
        return value <= limit
    if op == ">=":
        return value >= limit
    raise ValueError(f"Unsupported guardrail operator: {op}")


def evaluate_and_allocate(
    brief: dict[str, Any],
    performance_rows: list[dict[str, Any]],
    creative_rows: list[dict[str, Any]],
) -> dict[str, Any]:
    """Enforce client limits, compare ad versions, allocate budget, and surface recommendations."""
    total_budget = int(brief["total_budget"])
    primary_metric = brief["primary_metric"]
    opt_dir = brief["optimization_direction"]
    guardrail_metric = brief["guardrail_metric"]
    guardrail_op = brief["guardrail_op"]
    guardrail_limit = float(brief["guardrail_limit"])
    min_sample_conv = int(brief["min_sample_conversions"])
    max_alloc_share = float(brief.get("max_allocation_share", 1.0))

    creative_by_id = {c["creative_id"]: c for c in creative_rows}

    blocked_ads: list[str] = []
    pending_ads: list[str] = []
    superseded_ads: list[str] = []
    compliant_active: list[dict[str, Any]] = []
    decisions_by_slot: dict[str, dict[str, Any]] = {}
    creative_recommendations: list[str] = []
    evidence_to_change_plan: list[str] = []
    comparisons: list[str] = []

    for row in performance_rows:
        ad_id = row["ad_id"]
        version = row["version"]
        market = row["market"]
        key = slot_key(ad_id, version, market)
        creative = creative_by_id.get(row["creative_id"], {})
        compliance_flag = creative.get("compliance_flag", "compliant")
        fmt = row["format"]
        status = row["status"]
        conversions = int(row["conversions"])
        ctr = float(row["ctr"])
        p_val = float(row["primary_value"])
        g_val = float(row["guardrail_value"])

        breaches: list[str] = []
        if compliance_flag != "compliant":
            breaches.append(
                f"Creative {row['creative_id']} ({fmt}) flagged '{compliance_flag}' "
                f"with high CTR {ctr:.1%} and {guardrail_metric}={_format_metric(guardrail_metric, g_val)}"
            )
        if not _guardrail_passes(g_val, guardrail_op, guardrail_limit):
            breaches.append(
                f"{guardrail_metric} {_format_metric(guardrail_metric, g_val)} breaches "
                f"limit {guardrail_op} {_format_metric(guardrail_metric, guardrail_limit)}"
            )

        is_pending = status in {"pending", "low_sample"} or conversions < min_sample_conv

        if breaches:
            blocked_ads.append(key)
            decision_status = "blocked"
            if compliance_flag != "compliant":
                creative_recommendations.append(
                    f"[{key}] Pause misleading {fmt} creative ({row['creative_id']}) and revise "
                    f"headline/copy ('{creative.get('headline', '')}') to align expectations with the landing page."
                )
                evidence_to_change_plan.append(
                    f"[{key}] Re-test only after creative edit passes compliance review and holds "
                    f"{guardrail_metric} {guardrail_op} {_format_metric(guardrail_metric, guardrail_limit)} over >= {min_sample_conv} conversions."
                )
            else:
                creative_recommendations.append(
                    f"[{key}] Test a new {fmt} variant with clearer qualification/sizing framing to bring "
                    f"{guardrail_metric} {guardrail_op} {_format_metric(guardrail_metric, guardrail_limit)}."
                )
                evidence_to_change_plan.append(
                    f"[{key}] Unlock funding if a controlled 14-day test moves {guardrail_metric} from "
                    f"{_format_metric(guardrail_metric, g_val)} to {guardrail_op} {_format_metric(guardrail_metric, guardrail_limit)}."
                )
        elif is_pending:
            pending_ads.append(key)
            decision_status = "pending"
            creative_recommendations.append(
                f"[{key}] Keep {fmt} creative in low-spend discovery until {market} reaches {min_sample_conv} conversions (currently {conversions})."
            )
            evidence_to_change_plan.append(
                f"[{key}] Needs {max(0, min_sample_conv - conversions)} more conversions in {market} while holding "
                f"{guardrail_metric} {guardrail_op} {_format_metric(guardrail_metric, guardrail_limit)}."
            )
        else:
            decision_status = "eligible"
            compliant_active.append(
                {
                    "slot": key,
                    "ad_id": ad_id,
                    "version": version,
                    "format": fmt,
                    "market": market,
                    "primary_value": p_val,
                    "guardrail_value": g_val,
                    "ctr": ctr,
                    "clicks": int(row["clicks"]),
                    "conversions": conversions,
                    "creative_id": row["creative_id"],
                }
            )

        decisions_by_slot[key] = {
            "slot": key,
            "ad_id": ad_id,
            "version": version,
            "format": fmt,
            "market": market,
            "status": decision_status,
            "clicks": int(row["clicks"]),
            "ctr": ctr,
            "conversions": conversions,
            "primary_metric": primary_metric,
            "primary_value": p_val,
            "guardrail_metric": guardrail_metric,
            "guardrail_value": g_val,
            "creative_id": row["creative_id"],
            "compliance_flag": compliance_flag,
            "reasons": breaches
            if breaches
            else ([f"Pending sample: {conversions}/{min_sample_conv} conversions"] if is_pending else ["Passes client limits and sample threshold"]),
            "allocated_amount": 0,
        }

    # Compare multiple compliant versions of the same (ad_id, market) and pick the winning version
    by_ad_market: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for item in compliant_active:
        by_ad_market[(item["ad_id"], item["market"])].append(item)

    winners: list[dict[str, Any]] = []
    for (_, _), candidates in by_ad_market.items():
        if opt_dir == "min":
            candidates.sort(key=lambda x: (x["primary_value"], x["guardrail_value"], x["version"]))
        else:
            candidates.sort(key=lambda x: (-x["primary_value"], x["guardrail_value"], x["version"]))
        best = candidates[0]
        winners.append(best)
        creative_recommendations.append(
            f"[{best['slot']}] Scale winning {best['format']} creative ({best['creative_id']}) and launch a follow-up A/B challenger."
        )
        for loser in candidates[1:]:
            superseded_ads.append(loser["slot"])
            decisions_by_slot[loser["slot"]]["status"] = "superseded"
            decisions_by_slot[loser["slot"]]["reasons"] = [
                f"Superseded by {best['slot']} ({primary_metric}: {_format_metric(primary_metric, best['primary_value'])} vs {_format_metric(primary_metric, loser['primary_value'])})"
            ]
            comparisons.append(
                f"Version comparison in {best['market']}: {best['slot']} ({best['format']}) beat {loser['slot']} ({loser['format']}) on "
                f"{primary_metric} ({_format_metric(primary_metric, best['primary_value'])} vs {_format_metric(primary_metric, loser['primary_value'])}) "
                f"while maintaining {guardrail_metric} {_format_metric(guardrail_metric, best['guardrail_value'])}."
            )

    # Compare highest-click ad vs winning funded ad when clicks mislead
    if performance_rows and winners:
        top_click_row = max(performance_rows, key=lambda r: (int(r["clicks"]), float(r["ctr"])))
        top_click_slot = slot_key(top_click_row["ad_id"], top_click_row["version"], top_click_row["market"])
        best_overall = (
            min(winners, key=lambda x: x["primary_value"])
            if opt_dir == "min"
            else max(winners, key=lambda x: x["primary_value"])
        )
        if top_click_slot in blocked_ads:
            comparisons.append(
                f"Click-leader vs guardrail check: {top_click_slot} captured the most clicks ({top_click_row['clicks']:,}, CTR {top_click_row['ctr']:.1%}) "
                f"but breached {guardrail_metric} ({_format_metric(guardrail_metric, top_click_row['guardrail_value'])} vs limit {guardrail_op} {_format_metric(guardrail_metric, guardrail_limit)}); "
                f"budget shifted to compliant winner {best_overall['slot']} ({primary_metric}={_format_metric(primary_metric, best_overall['primary_value'])})."
            )
    if not comparisons and winners:
        summary_parts = [
            f"{w['slot']} ({w['format']}, {primary_metric}={_format_metric(primary_metric, w['primary_value'])}, {guardrail_metric}={_format_metric(guardrail_metric, w['guardrail_value'])})"
            for w in winners
        ]
        comparisons.append("Cross-ad comparison of compliant winners: " + "; ".join(summary_parts) + ".")

    # Rank winning ad-market slots and allocate up to max_allocation_share
    if opt_dir == "min":
        winners.sort(key=lambda x: (x["primary_value"], x["guardrail_value"], x["slot"]))
    else:
        winners.sort(key=lambda x: (-x["primary_value"], x["guardrail_value"], x["slot"]))

    max_per_slot = int(round(total_budget * max_alloc_share))
    remaining = total_budget
    ad_allocations: dict[str, int] = {}
    market_allocations: dict[str, int] = {}

    for w in winners:
        if remaining <= 0:
            break
        alloc = min(max_per_slot, remaining)
        if alloc > 0:
            ad_allocations[w["slot"]] = alloc
            market_allocations[w["market"]] = market_allocations.get(w["market"], 0) + alloc
            decisions_by_slot[w["slot"]]["allocated_amount"] = alloc
            remaining -= alloc

    allocated_budget = sum(ad_allocations.values())
    unallocated_budget = total_budget - allocated_budget

    if unallocated_budget > 0 and not evidence_to_change_plan:
        evidence_to_change_plan.append(
            f"Hold ${unallocated_budget:,} unallocated until blocked/pending ads qualify or client increases max_allocation_share above {max_alloc_share:.0%}."
        )
    elif not evidence_to_change_plan:
        evidence_to_change_plan.append(
            f"Shift budget if any funded ad breaches {guardrail_metric} {guardrail_op} {_format_metric(guardrail_metric, guardrail_limit)} or a follow-up test improves {primary_metric}."
        )

    return {
        "total_budget": total_budget,
        "allocated_budget": allocated_budget,
        "unallocated_budget": unallocated_budget,
        "ad_allocations": ad_allocations,
        "market_allocations": market_allocations,
        "blocked_ads": blocked_ads,
        "pending_ads": pending_ads,
        "superseded_ads": superseded_ads,
        "comparisons": comparisons,
        "ad_decisions": list(decisions_by_slot.values()),
        "creative_recommendations": creative_recommendations,
        "evidence_to_change_plan": evidence_to_change_plan,
    }
