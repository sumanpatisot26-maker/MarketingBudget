"""Traced data-retrieval tools for the Marketing Budget Review Agent."""

from __future__ import annotations

import csv
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

DEFAULT_DATA_DIR = Path(__file__).resolve().parent.parent / "data"


class ToolTracer:
    """Provides traced access to campaign briefs, performance metrics, and creative assets."""

    def __init__(self, data_dir: Path | str | None = None) -> None:
        self.data_dir = Path(data_dir) if data_dir else DEFAULT_DATA_DIR
        self.traces: list[dict[str, Any]] = []
        self._briefs = self._load_json("client_briefs.json")
        self._creatives = self._load_json("creatives.json")
        self._performance = self._load_csv("performance_metrics.csv")

    def _load_json(self, filename: str) -> list[dict[str, Any]]:
        path = self.data_dir / filename
        with path.open("r", encoding="utf-8") as f:
            return json.load(f)

    def _load_csv(self, filename: str) -> list[dict[str, Any]]:
        path = self.data_dir / filename
        rows: list[dict[str, Any]] = []
        int_cols = {"impressions", "clicks", "conversions"}
        float_cols = {"spend", "revenue", "cpa", "roas", "ctr", "primary_value", "guardrail_value"}
        with path.open("r", encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                parsed: dict[str, Any] = dict(row)
                for col in int_cols:
                    parsed[col] = int(parsed[col])
                for col in float_cols:
                    parsed[col] = float(parsed[col])
                rows.append(parsed)
        return rows

    def _record(self, tool_name: str, args: dict[str, Any], result: Any) -> Any:
        self.traces.append(
            {
                "tool": tool_name,
                "args": args,
                "timestamp": datetime.now(timezone.utc).isoformat(),
                "result": result,
            }
        )
        return result

    def reset_traces(self) -> None:
        self.traces = []

    def get_client_brief(self, campaign_id: str) -> dict[str, Any]:
        """Retrieve client brief, total budget, primary goal metric, and protected guardrail limit."""
        match = next((b for b in self._briefs if b["campaign_id"] == campaign_id), None)
        result = dict(match) if match else {"error": f"Campaign {campaign_id} not found"}
        return self._record("get_client_brief", {"campaign_id": campaign_id}, result)

    def query_performance(
        self,
        campaign_id: str,
        market: str | None = None,
        ad_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Query ad-version and market-level performance metrics for a campaign."""
        rows = [
            dict(r)
            for r in self._performance
            if r["campaign_id"] == campaign_id
            and (market is None or r["market"] == market)
            and (ad_id is None or r["ad_id"] == ad_id)
        ]
        return self._record(
            "query_performance",
            {"campaign_id": campaign_id, "market": market, "ad_id": ad_id},
            rows,
        )

    def inspect_creative(
        self,
        campaign_id: str,
        creative_id: str | None = None,
        ad_id: str | None = None,
    ) -> list[dict[str, Any]]:
        """Inspect copy, image brief, video script, compliance flag, and review notes."""
        rows = [
            dict(c)
            for c in self._creatives
            if c["campaign_id"] == campaign_id
            and (creative_id is None or c["creative_id"] == creative_id)
            and (ad_id is None or c["ad_id"] == ad_id)
        ]
        return self._record(
            "inspect_creative",
            {"campaign_id": campaign_id, "creative_id": creative_id, "ad_id": ad_id},
            rows,
        )
