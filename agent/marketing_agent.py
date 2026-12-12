"""Marketing Budget Review Agent with google-genai support and deterministic local fallback."""

from __future__ import annotations

import os
import re
import time
from pathlib import Path
from typing import Any

from agent.budget_engine import evaluate_and_allocate
from agent.tools import ToolTracer

_PLACEHOLDER_KEYS = {"", "paste_your_key_here", "your_api_key_here", "your_gemini_api_key"}


def _load_env_file(env_path: Path) -> None:
    """Load key=value pairs from .env without requiring external dependencies."""
    try:
        from dotenv import load_dotenv  # type: ignore

        load_dotenv(env_path, override=False)
        return
    except ImportError:
        pass

    if not env_path.exists():
        return
    for line in env_path.read_text(encoding="utf-8").splitlines():
        stripped = line.strip()
        if not stripped or stripped.startswith("#") or "=" not in stripped:
            continue
        key, val = stripped.split("=", 1)
        key = key.strip()
        val = val.strip().strip('"').strip("'")
        os.environ.setdefault(key, val)


class MarketingBudgetAgent:
    """Reviews campaign budgets across ads, creative versions, and markets."""

    def __init__(
        self,
        data_dir: Path | str | None = None,
        env_path: Path | str | None = None,
        model_name: str | None = None,
    ) -> None:
        root_dir = Path(__file__).resolve().parent.parent
        _load_env_file(Path(env_path) if env_path else root_dir / ".env")
        self.data_dir = Path(data_dir) if data_dir else root_dir / "data"
        self.model_name = model_name or os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()
        self.api_key = os.getenv("GEMINI_API_KEY", "").strip()
        self._genai_client: Any = None

    def _can_use_gemini(self) -> bool:
        if not self.api_key or self.api_key.lower() in _PLACEHOLDER_KEYS:
            return False
        try:
            from google import genai  # type: ignore  # noqa: F401

            return True
        except ImportError:
            return False

    def _get_client(self) -> Any:
        if self._genai_client is None:
            from google import genai  # type: ignore

            self._genai_client = genai.Client(api_key=self.api_key)
        return self._genai_client

    def _run_gemini_summary(
        self,
        request: dict[str, Any],
        brief: dict[str, Any],
        plan: dict[str, Any],
    ) -> tuple[str, str]:
        """Use google-genai to synthesize an executive review summary grounded in tool outputs."""
        prompt = (
            "You are a Marketing Budget Review Agent. Summarize this verified campaign plan in 2-3 "
            "concise sentences citing exact dollar splits, ad IDs/versions, markets, and unallocated reserves.\n"
            f"Campaign: {brief['campaign_name']} ({brief['campaign_id']})\n"
            f"Objective: {brief['objective']}\n"
            f"Total Budget: ${plan['total_budget']:,}\n"
            f"Ad Allocations: {plan['ad_allocations']}\n"
            f"Unallocated Reserve: ${plan['unallocated_budget']:,}\n"
            f"Blocked Ads: {plan['blocked_ads']}\n"
            f"Pending Ads: {plan['pending_ads']}\n"
            f"Comparisons: {plan['comparisons']}\n"
            f"Request: {request['prompt']}"
        )

        client = self._get_client()
        last_error: Exception | None = None
        for attempt in range(6):
            try:
                response = client.models.generate_content(model=self.model_name, contents=prompt)
                text = (response.text or "").strip()
                if text:
                    return text, "gemini"
            except Exception as exc:
                last_error = exc
                err_str = str(exc)
                if "429" in err_str or "RESOURCE_EXHAUSTED" in err_str:
                    match = re.search(r"retry in (\d+(?:\.\d+)?)s", err_str, flags=re.IGNORECASE)
                    wait_s = min(65.0, float(match.group(1)) + 2.0) if match else float(min(60, 4 * (2 ** attempt)))
                    time.sleep(wait_s)
                    continue
                break

        if last_error is not None:
            print(f"[warn] Gemini call failed for {brief['campaign_id']}: {last_error}")
        return self._build_local_summary(brief, plan), "local_fallback"

    @staticmethod
    def _build_local_summary(brief: dict[str, Any], plan: dict[str, Any]) -> str:
        alloc_str = (
            ", ".join(f"{slot}: ${amt:,}" for slot, amt in plan["ad_allocations"].items())
            if plan["ad_allocations"]
            else "none"
        )
        blocked_str = ", ".join(plan["blocked_ads"]) if plan["blocked_ads"] else "none"
        pending_str = ", ".join(plan["pending_ads"]) if plan["pending_ads"] else "none"
        return (
            f"Reviewed {brief['campaign_name']} (${plan['total_budget']:,} budget; goal: {brief['objective']}). "
            f"Funded ${plan['allocated_budget']:,} ({alloc_str}); held ${plan['unallocated_budget']:,} unallocated. "
            f"Blocked: {blocked_str}. Pending: {pending_str}."
        )

    def review_request(self, request: dict[str, Any], use_llm: bool = True) -> dict[str, Any]:
        """Run a full traced review for a single marketing request."""
        campaign_id = request["campaign_id"]
        tracer = ToolTracer(data_dir=self.data_dir)

        # 1. Retrieve client brief, ad performance, and creative copy/image/video details
        brief = tracer.get_client_brief(campaign_id)
        performance_rows = tracer.query_performance(campaign_id)
        creative_rows = tracer.inspect_creative(campaign_id)

        # 2. Enforce dynamic guardrails, version comparisons, and exact budget math
        plan = evaluate_and_allocate(brief, performance_rows, creative_rows)

        # 3. Synthesize summary via Gemini when configured, or deterministic fallback
        if use_llm and self._can_use_gemini():
            summary, mode = self._run_gemini_summary(request, brief, plan)
        else:
            summary = self._build_local_summary(brief, plan)
            mode = "local_fallback"

        return {
            "request_id": request["request_id"],
            "campaign_id": campaign_id,
            "client_name": brief["client_name"],
            "campaign_name": brief["campaign_name"],
            "industry": brief["industry"],
            "objective": brief["objective"],
            "primary_metric": brief["primary_metric"],
            "guardrail_metric": brief["guardrail_metric"],
            "guardrail_op": brief["guardrail_op"],
            "guardrail_limit": brief["guardrail_limit"],
            "mode": mode,
            "summary": summary,
            "tool_traces": tracer.traces,
            **plan,
        }
