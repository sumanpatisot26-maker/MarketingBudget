# Marketing Budget Review Agent

An agentic budget-allocation and guardrail-enforcement system for reviewing 30 multi-ad, multi-version (`copy`, `image`, `video`) marketing campaigns across global markets.

Built with `google-genai` (with automatic deterministic `local_fallback` mode), traced evidence-retrieval tools, an automated 3-pillar evaluator, batch CSV submission export, and a Streamlit dashboard.

---

## Features

- **Traced Evidence Retrieval (`agent/tools.py`)**: `ToolTracer` records every call and payload for:
  - `get_client_brief(campaign_id)` — budget, primary optimization goal (`min` or `max`), and protected guardrail limit (e.g., `return_rate <= 8%`, `cost_per_download <= $14.00`, `complaint_rate <= 2%`, `cpa <= $85.00`).
  - `query_performance(campaign_id, market=None, ad_id=None)` — ad-version and market-level impressions, clicks, CTR, conversions, primary metric, and guardrail metric.
  - `inspect_creative(campaign_id, creative_id=None, ad_id=None)` — copy, image brief, video script, compliance flag (`compliant` vs. `misleading_creative`), and review notes.
- **Guardrail & Budget Engine (`agent/budget_engine.py`)**:
  - Blocks high-click or misleading ads that breach client guardrails.
  - Compares competing creative versions (`v1` vs. `v2`) within the same ad and market, funding only the top compliant winner.
  - Leaves pending/low-sample or unsupported spend in `unallocated_budget`, enforcing exact integer math (`allocated_budget + unallocated_budget == total_budget`).
  - Outputs grounded comparisons, creative edits/next A/B test recommendations, and exact evidence that would change the plan.
- **LLM + Deterministic Fallback (`agent/marketing_agent.py`)**: Uses `google-genai` (`gemini-3.5-flash-lite` by default, configurable via `GEMINI_MODEL`) with automatic `retryDelay` rate-limit handling and deterministic `local_fallback` mode when no API key is configured.
- **Automated 3-Pillar Evaluator (`eval/evaluator.py`)**:
  - **Evidence Retrieval**: Verifies all three traced tools were called for each campaign.
  - **Grounded Comparisons**: Verifies zero funding for misleading/pending ads, grounded comparisons, and exact validation matches on the 6 labeled requests.
  - **Constraint Compliance**: Verifies exact budget sums, per-slot allocation caps, and strict client guardrail adherence.
- **Batch Runner & Streamlit Dashboard (`run_batch.py`, `app.py`)**:
  - Exports `outputs/submission.csv` and `outputs/eval_report.json` across all 30 requests (`30/30` passing).
  - Interactive dashboard to inspect budget splits, ad-version tables, creative assets, evaluation checks, and download `submission.csv`.

---

## Project Structure

```text
├── agent/
│   ├── __init__.py
│   ├── tools.py            # Traced data tools (get_client_brief, query_performance, inspect_creative)
│   ├── budget_engine.py    # Guardrails, version comparisons, and exact budget allocation
│   └── marketing_agent.py  # MarketingBudgetAgent (google-genai + local_fallback)
├── data/
│   ├── client_briefs.json
│   ├── creatives.json
│   ├── marketing_requests.json
│   └── performance_metrics.csv
├── eval/
│   ├── __init__.py
│   └── evaluator.py        # 3-pillar automated evaluator
├── outputs/
│   ├── eval_report.json
│   └── submission.csv
├── app.py                  # Streamlit dashboard
├── generate_data.py        # Deterministic 30-campaign dataset generator
├── run_batch.py            # Batch runner exporting submission.csv & eval_report.json
├── requirements.txt
└── .env.example
```

---

## Quickstart (Local)

```bash
git clone https://github.com/sumanpatisot26-maker/MarketingBudget.git
cd MarketingBudget

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Optional — enable live Gemini summaries by creating `.env` from `.env.example`:

```bash
cp .env.example .env
# Add your Gemini API key inside .env:
# GEMINI_API_KEY=your_api_key_here
```

*(Without `GEMINI_API_KEY`, the agent automatically runs in `local_fallback` mode.)*

### Run Evaluator & Batch Submission

```bash
python3 eval/evaluator.py
python3 run_batch.py
```

Outputs are written to `outputs/submission.csv` and `outputs/eval_report.json`.

### Launch the Streamlit Dashboard

```bash
streamlit run app.py
```

---

## Deploying to Streamlit Community Cloud

1. Open [share.streamlit.io](https://share.streamlit.io) and select **`sumanpatisot26-maker/MarketingBudget`** (`main` branch, main file `app.py`).
2. Under **Advanced settings → Secrets**, add your Gemini API key in valid TOML format:
   ```toml
   GEMINI_API_KEY = "your_api_key_here"
   ```
3. Click **Deploy**. `app.py` automatically loads `GEMINI_API_KEY` from `st.secrets` into `os.environ`.
