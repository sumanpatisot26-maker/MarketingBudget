"""Streamlit dashboard for inspecting Marketing Budget Review Agent results."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pandas as pd
import streamlit as st

from run_batch import run_batch

ROOT_DIR = Path(__file__).resolve().parent
OUTPUTS_DIR = ROOT_DIR / "outputs"
REPORT_PATH = OUTPUTS_DIR / "eval_report.json"
SUBMISSION_PATH = OUTPUTS_DIR / "submission.csv"

st.set_page_config(page_title="Marketing Budget Review Agent", layout="wide")


def _sync_streamlit_secrets() -> None:
    """Copy GEMINI_API_KEY from st.secrets into os.environ for Streamlit Community Cloud."""
    try:
        if "GEMINI_API_KEY" in st.secrets and st.secrets["GEMINI_API_KEY"]:
            os.environ["GEMINI_API_KEY"] = str(st.secrets["GEMINI_API_KEY"]).strip()
        if "GEMINI_MODEL" in st.secrets and st.secrets["GEMINI_MODEL"]:
            os.environ["GEMINI_MODEL"] = str(st.secrets["GEMINI_MODEL"]).strip()
    except Exception:
        pass


_sync_streamlit_secrets()
st.title("Marketing Budget Review Agent")
st.caption("Ad-version & market budget optimization with traced evidence, client guardrails, and automated evaluation.")


def load_or_run_report() -> dict:
    if not REPORT_PATH.exists() or not SUBMISSION_PATH.exists():
        with st.spinner("Running batch review for 30 campaigns..."):
            return run_batch()
    data = json.loads(REPORT_PATH.read_text(encoding="utf-8"))
    # Re-run automatically if older schema report is present on disk
    if data.get("results") and "ad_allocations" not in data["results"][0]:
        with st.spinner("Refreshing batch review with updated ad-version schema..."):
            return run_batch()
    return data


with st.sidebar:
    st.header("Controls")
    if st.button("Re-run Batch Evaluation", width="stretch"):
        with st.spinner("Running batch review..."):
            run_batch()
        st.rerun()

report = load_or_run_report()
summary = report["summary"]
results = report["results"]
evals_by_id = {e["request_id"]: e for e in report["evaluations"]}

total_alloc_all = sum(r["allocated_budget"] for r in results)
total_unalloc_all = sum(r["unallocated_budget"] for r in results)

k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Campaigns Reviewed", summary["total_requests"])
k2.metric("Eval Pass Rate", f"{summary['passed_requests']}/{summary['total_requests']} ({summary['pass_rate']:.0%})")
k3.metric("Validation (Labeled)", f"{summary['validation_passed']}/{summary['validation_requests']}")
k4.metric("Total Allocated", f"${total_alloc_all:,}")
k5.metric("Total Unallocated", f"${total_unalloc_all:,}")

if SUBMISSION_PATH.exists():
    st.download_button(
        label="Download submission.csv",
        data=SUBMISSION_PATH.read_bytes(),
        file_name="submission.csv",
        mime="text/csv",
    )

st.divider()

options = [
    f"{r['campaign_id']} — {r['campaign_name']} ({'PASS' if evals_by_id[r['request_id']]['passed'] else 'FAIL'})"
    for r in results
]
selected_idx = st.selectbox("Select Campaign to Inspect", range(len(options)), format_func=lambda i: options[i])
res = results[selected_idx]
ev = evals_by_id[res["request_id"]]

st.subheader(f"{res['campaign_name']} ({res['campaign_id']})")
st.info(f"**Client Goal & Protected Limit:** {res['objective']}  \n**Decision Summary:** {res['summary']}")

c1, c2, c3, c4 = st.columns(4)
c1.metric("Total Budget", f"${res['total_budget']:,}")
c2.metric("Allocated Budget", f"${res['allocated_budget']:,}")
c3.metric("Unallocated Reserve", f"${res['unallocated_budget']:,}")
c4.metric("Eval Score", f"{ev['score']:.0%} ({'PASS' if ev['passed'] else 'FAIL'})")

split_data = dict(res["ad_allocations"])
if res["unallocated_budget"] > 0:
    split_data["Unallocated Reserve"] = res["unallocated_budget"]

col_left, col_right = st.columns([1, 1.3])
with col_left:
    st.markdown("#### Ad & Market Budget Split")
    if split_data:
        split_df = pd.DataFrame(
            [{"Allocation Slot": k, "Amount ($)": v} for k, v in split_data.items()]
        ).set_index("Allocation Slot")
        st.bar_chart(split_df)
    else:
        st.info("No budget allocated; 100% held in reserve.")

with col_right:
    st.markdown("#### Ad Versions, Formats & Guardrails")
    ad_df = pd.DataFrame(res["ad_decisions"])
    display_cols = [
        "slot",
        "format",
        "status",
        "allocated_amount",
        "clicks",
        "ctr",
        "conversions",
        "primary_value",
        "guardrail_value",
        "compliance_flag",
    ]
    st.dataframe(ad_df[display_cols], width="stretch", hide_index=True)

if res.get("comparisons"):
    st.markdown("#### Grounded Ad & Version Comparisons")
    for cmp_item in res["comparisons"]:
        st.markdown(f"- {cmp_item}")

rec_col, ev_col = st.columns(2)
with rec_col:
    st.markdown("#### Creative Edits & Next Tests")
    for item in res["creative_recommendations"]:
        st.markdown(f"- {item}")

with ev_col:
    st.markdown("#### Evidence That Would Change Plan")
    for item in res["evidence_to_change_plan"]:
        st.markdown(f"- {item}")

st.divider()

p1, p2, p3 = st.columns(3)
for col, (pillar_name, pillar_data) in zip((p1, p2, p3), ev["pillars"].items()):
    label = pillar_name.replace("_", " ").title()
    status_txt = "PASS" if pillar_data["passed"] else "FAIL"
    col.markdown(f"**{label}: {status_txt}**")
    for chk, ok in pillar_data["checks"].items():
        col.write(f"{'✅' if ok else '❌'} `{chk}`")

with st.expander("Inspect Creative Assets (Copy / Image / Video) & Raw Tool Traces"):
    for idx, trace in enumerate(res["tool_traces"], start=1):
        st.markdown(f"**{idx}. `{trace['tool']}`** — args: `{json.dumps(trace['args'])}`")
        st.json(trace["result"])
