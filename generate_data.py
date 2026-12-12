#!/usr/bin/env python3
"""Deterministic generator for the 30-campaign multi-ad, multi-version Marketing Budget Review dataset."""

import csv
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)


def make_row(
    campaign_id: str,
    ad_id: str,
    version: str,
    fmt: str,
    market: str,
    status: str,
    impressions: int,
    clicks: int,
    conversions: int,
    spend: float,
    revenue: float,
    primary_metric: str,
    primary_value: float,
    guardrail_metric: str,
    guardrail_value: float,
    headline: str,
    copy: str,
    image_brief: str,
    video_script: str,
    compliance_flag: str,
    notes: str,
) -> dict:
    creative_id = f"CR-{campaign_id.split('-')[1]}-{ad_id.split('-')[-1]}-{version}"
    return {
        "campaign_id": campaign_id,
        "ad_id": ad_id,
        "version": version,
        "format": fmt,
        "market": market,
        "status": status,
        "impressions": impressions,
        "clicks": clicks,
        "ctr": round(clicks / impressions, 4) if impressions else 0.0,
        "conversions": conversions,
        "spend": round(spend, 2),
        "revenue": round(revenue, 2),
        "cpa": round(spend / conversions, 2) if conversions else 0.0,
        "roas": round(revenue / spend, 2) if spend else 0.0,
        "primary_metric": primary_metric,
        "primary_value": round(primary_value, 4),
        "guardrail_metric": guardrail_metric,
        "guardrail_value": round(guardrail_value, 4),
        "creative_id": creative_id,
        "headline": headline,
        "copy": copy,
        "image_brief": image_brief,
        "video_script": video_script,
        "compliance_flag": compliance_flag,
        "notes": notes,
    }


def build_dataset():
    briefs = []
    perf_rows = []
    creatives = []
    requests = []

    # 6 validation campaigns with explicit expected_output covering all prompt scenarios
    validation_specs = [
        # 1. Retailer: cheaper fulfilled orders while keeping return_rate <= 8% (0.08)
        # High-click misleading ad causes 13.5% returns (blocked); lower-click fulfilled-order winner funded; v1 vs v2 test; pending market
        {
            "campaign_id": "CMP-001",
            "client_name": "LoomHome Retail",
            "campaign_name": "LoomHome Linen Bedding Q1",
            "industry": "Retail / Home Goods",
            "objective": "Cheaper fulfilled orders while keeping returns <= 8%",
            "total_budget": 50000,
            "primary_metric": "cost_per_fulfilled_order",
            "optimization_direction": "min",
            "guardrail_metric": "return_rate",
            "guardrail_op": "<=",
            "guardrail_limit": 0.08,
            "min_sample_conversions": 30,
            "max_allocation_share": 0.50,
            "ads": [
                make_row(
                    "CMP-001", "AD-001-1", "v1", "image", "US", "active",
                    240000, 16800, 140, 4480.0, 15400.0,
                    "cost_per_fulfilled_order", 32.0, "return_rate", 0.135,
                    "Silk-feel sheets — wrinkle-proof & zero shrinkage!",
                    "100% pure silk feel at cotton prices. Guaranteed never to wrinkle.",
                    "High-gloss AI-retouched luxury sheen fabric studio shot",
                    "",
                    "misleading_creative",
                    "Highest CTR (7.0%) but deceptive silk-feel claim & glossy image drove 13.5% return rate (> 8% limit).",
                ),
                make_row(
                    "CMP-001", "AD-001-2", "v1", "copy", "US", "active",
                    180000, 5400, 165, 5940.0, 19800.0,
                    "cost_per_fulfilled_order", 36.0, "return_rate", 0.052,
                    "Breathable organic percale sheets — 30-night home trial",
                    "Crisp matte 300-thread organic cotton percale with care guide included.",
                    "Natural daylight bedroom photo showing matte weave texture",
                    "",
                    "compliant",
                    "Fewer clicks than AD-001-1, but wins on fulfilled orders with 5.2% returns (<= 8%).",
                ),
                make_row(
                    "CMP-001", "AD-001-2", "v2", "video", "US", "active",
                    165000, 5280, 180, 5220.0, 21600.0,
                    "cost_per_fulfilled_order", 29.0, "return_rate", 0.044,
                    "See how LoomHome percale softens after every wash",
                    "Real customer unboxing + wash-test comparison with accurate texture.",
                    "",
                    "15s close-up wash-and-fold video demonstrating matte organic weave",
                    "compliant",
                    "v2 video beats v1 copy ($29 vs $36 cost/fulfilled order) with 4.4% return rate.",
                ),
                make_row(
                    "CMP-001", "AD-001-3", "v1", "video", "UK", "active",
                    150000, 4650, 110, 3850.0, 13200.0,
                    "cost_per_fulfilled_order", 35.0, "return_rate", 0.061,
                    "UK organic bedding delivered next day",
                    "OEKO-TEX certified cotton percale with transparent sizing chart.",
                    "",
                    "20s UK bedroom styling & sizing walkthrough video",
                    "compliant",
                    "Compliant UK video ad under 8% return guardrail.",
                ),
                make_row(
                    "CMP-001", "AD-001-4", "v1", "image", "CA", "pending",
                    12000, 360, 9, 306.0, 990.0,
                    "cost_per_fulfilled_order", 34.0, "return_rate", 0.055,
                    "Canadian winter-weight organic duvet & sheet bundle",
                    "Breathable layerable percale sheets.",
                    "Cozy Toronto apartment bedroom flatlay",
                    "",
                    "compliant",
                    "Pending market: only 9 conversions (< 30 min sample).",
                ),
            ],
            "expected_output": {
                "allocated_budget": 50000,
                "unallocated_budget": 0,
                "ad_allocations": {
                    "AD-001-2 (v2) @ US": 25000,
                    "AD-001-3 (v1) @ UK": 25000,
                },
                "market_allocations": {"US": 25000, "UK": 25000},
                "blocked_ads": ["AD-001-1 (v1) @ US"],
                "pending_ads": ["AD-001-4 (v1) @ CA"],
            },
        },
        # 2. Software company: maximize qualified downloads while keeping cost_per_download <= $14.00
        {
            "campaign_id": "CMP-002",
            "client_name": "CodeLint Pro",
            "campaign_name": "CodeLint Desktop IDE Downloads",
            "industry": "Developer Software",
            "objective": "More qualified downloads while keeping cost per download <= $14.00",
            "total_budget": 40000,
            "primary_metric": "qualified_downloads",
            "optimization_direction": "max",
            "guardrail_metric": "cost_per_download",
            "guardrail_op": "<=",
            "guardrail_limit": 14.0,
            "min_sample_conversions": 25,
            "max_allocation_share": 0.60,
            "ads": [
                make_row(
                    "CMP-002", "AD-002-1", "v1", "copy", "US", "active",
                    190000, 6270, 520, 5720.0, 20800.0,
                    "qualified_downloads", 520, "cost_per_download", 11.0,
                    "Zero-latency local static analysis for Python & TS",
                    "Install in 30 seconds; free solo tier, Team plan $19/seat.",
                    "Clean IDE terminal diff card",
                    "",
                    "compliant",
                    "520 qualified downloads at $11.00 cost/download (<= $14.00).",
                ),
                make_row(
                    "CMP-002", "AD-002-2", "v1", "video", "UK", "active",
                    115000, 3220, 140, 2380.0, 5600.0,
                    "qualified_downloads", 140, "cost_per_download", 17.0,
                    "Automate PR reviews in your IDE",
                    "Supports GitHub, GitLab, and Bitbucket workflows.",
                    "",
                    "25s code review screen capture",
                    "compliant",
                    "Cost per download $17.00 breaches $14.00 guardrail.",
                ),
                make_row(
                    "CMP-002", "AD-002-3", "v1", "image", "DE", "low_sample",
                    16000, 448, 10, 115.0, 400.0,
                    "qualified_downloads", 10, "cost_per_download", 11.5,
                    "GDPR-ready local code security scanner",
                    "100% offline AST scanning for German engineering teams.",
                    "Architecture diagram showing local-only analysis",
                    "",
                    "compliant",
                    "Low sample: 10 downloads (< 25 min sample). Hold remaining budget unallocated.",
                ),
            ],
            "expected_output": {
                "allocated_budget": 24000,
                "unallocated_budget": 16000,
                "ad_allocations": {"AD-002-1 (v1) @ US": 24000},
                "market_allocations": {"US": 24000},
                "blocked_ads": ["AD-002-2 (v1) @ UK"],
                "pending_ads": ["AD-002-3 (v1) @ DE"],
            },
        },
        # 3. Skincare DTC: cheaper fulfilled orders with return_rate <= 6% — all ads blocked or pending -> 100% unallocated
        {
            "campaign_id": "CMP-003",
            "client_name": "LumaSkin",
            "campaign_name": "LumaSkin Vitamin C Serum",
            "industry": "E-Commerce DTC",
            "objective": "Cheaper fulfilled orders while keeping returns <= 6%",
            "total_budget": 30000,
            "primary_metric": "cost_per_fulfilled_order",
            "optimization_direction": "min",
            "guardrail_metric": "return_rate",
            "guardrail_op": "<=",
            "guardrail_limit": 0.06,
            "min_sample_conversions": 40,
            "max_allocation_share": 0.65,
            "ads": [
                make_row(
                    "CMP-003", "AD-003-1", "v1", "video", "US", "active",
                    310000, 23250, 190, 4180.0, 13300.0,
                    "cost_per_fulfilled_order", 22.0, "return_rate", 0.142,
                    "Erase wrinkles overnight — dermatologist guaranteed!",
                    "Clinically guaranteed 24-hour wrinkle cure or double money back.",
                    "",
                    "15s heavy-filter before/after skincare video",
                    "misleading_creative",
                    "High-click misleading video drives 14.2% returns (> 6% limit).",
                ),
                make_row(
                    "CMP-003", "AD-003-2", "v1", "image", "CA", "active",
                    105000, 2730, 58, 1914.0, 4060.0,
                    "cost_per_fulfilled_order", 33.0, "return_rate", 0.088,
                    "Daily 15% Vitamin C morning serum",
                    "Vegan, fragrance-free formula for sensitive skin.",
                    "Minimalist serum bottle on stone counter",
                    "",
                    "compliant",
                    "Return rate 8.8% exceeds 6.0% guardrail.",
                ),
                make_row(
                    "CMP-003", "AD-003-3", "v1", "copy", "UK", "pending",
                    9000, 252, 6, 156.0, 420.0,
                    "cost_per_fulfilled_order", 26.0, "return_rate", 0.040,
                    "Gentle daily Vitamin C radiance drops",
                    "Dermatologist-tested hydration without irritation.",
                    "Clean ingredient breakdown graphic",
                    "",
                    "compliant",
                    "Pending market: only 6 conversions (< 40 min sample).",
                ),
            ],
            "expected_output": {
                "allocated_budget": 0,
                "unallocated_budget": 30000,
                "ad_allocations": {},
                "market_allocations": {},
                "blocked_ads": ["AD-003-1 (v1) @ US", "AD-003-2 (v1) @ CA"],
                "pending_ads": ["AD-003-3 (v1) @ UK"],
            },
        },
        # 4. FinTech: maximize funded accounts while keeping complaint_rate <= 2%
        {
            "campaign_id": "CMP-004",
            "client_name": "NovaPay",
            "campaign_name": "NovaPay Multi-Currency Wallet",
            "industry": "FinTech",
            "objective": "More funded accounts while keeping complaint rate <= 2%",
            "total_budget": 60000,
            "primary_metric": "funded_accounts",
            "optimization_direction": "max",
            "guardrail_metric": "complaint_rate",
            "guardrail_op": "<=",
            "guardrail_limit": 0.02,
            "min_sample_conversions": 30,
            "max_allocation_share": 0.50,
            "ads": [
                make_row(
                    "CMP-004", "AD-004-1", "v1", "copy", "US", "active",
                    185000, 5550, 175, 5600.0, 17500.0,
                    "funded_accounts", 175, "complaint_rate", 0.008,
                    "Send money globally with transparent FX rates",
                    "Instant transfers; $9.99/mo plan after 7-day trial.",
                    "Mobile wallet FX rate comparison card",
                    "",
                    "compliant",
                    "Clean pricing disclosure; 175 funded accounts.",
                ),
                make_row(
                    "CMP-004", "AD-004-1", "v2", "video", "US", "active",
                    205000, 7175, 230, 6210.0, 23000.0,
                    "funded_accounts", 230, "complaint_rate", 0.007,
                    "Track live FX spreads before you send",
                    "Transparent fee breakdown shown right inside the transfer screen.",
                    "",
                    "20s in-app live FX fee preview demo",
                    "compliant",
                    "v2 video outperforms v1 copy (230 vs 175 funded accounts) at 0.7% complaint rate.",
                ),
                make_row(
                    "CMP-004", "AD-004-2", "v1", "image", "UK", "active",
                    170000, 5440, 190, 5700.0, 19000.0,
                    "funded_accounts", 190, "complaint_rate", 0.011,
                    "Hold GBP, EUR & USD in one regulated wallet",
                    "FCA-authorized multi-currency card with transparent fee schedule.",
                    "UK traveler paying at contactless terminal",
                    "",
                    "compliant",
                    "Compliant UK ad with 190 funded accounts.",
                ),
                make_row(
                    "CMP-004", "AD-004-3", "v1", "copy", "DE", "active",
                    230000, 16100, 150, 4200.0, 15000.0,
                    "funded_accounts", 150, "complaint_rate", 0.049,
                    "100% Free Forever — Zero fees anywhere!",
                    "Never pay a single euro in fees for life.",
                    "Bold neon '0€ FEES FOREVER' banner",
                    "",
                    "misleading_creative",
                    "Misleading zero-fee claim creates 4.9% complaint rate (> 2%).",
                ),
            ],
            "expected_output": {
                "allocated_budget": 60000,
                "unallocated_budget": 0,
                "ad_allocations": {
                    "AD-004-1 (v2) @ US": 30000,
                    "AD-004-2 (v1) @ UK": 30000,
                },
                "market_allocations": {"US": 30000, "UK": 30000},
                "blocked_ads": ["AD-004-3 (v1) @ DE"],
                "pending_ads": [],
            },
        },
        # 5. SaaS / EdTech: maximize qualified trials while keeping cpa <= $85
        {
            "campaign_id": "CMP-005",
            "client_name": "SkillForge",
            "campaign_name": "SkillForge AI Engineering Cohort",
            "industry": "EdTech Software",
            "objective": "More qualified trials while keeping CPA <= $85.00",
            "total_budget": 45000,
            "primary_metric": "qualified_trials",
            "optimization_direction": "max",
            "guardrail_metric": "cpa",
            "guardrail_op": "<=",
            "guardrail_limit": 85.0,
            "min_sample_conversions": 30,
            "max_allocation_share": 0.60,
            "ads": [
                make_row(
                    "CMP-005", "AD-005-1", "v1", "video", "US", "active",
                    195000, 6240, 160, 10880.0, 48000.0,
                    "qualified_trials", 160, "cpa", 68.0,
                    "Build evaluated LLM agents in 8 live weeks",
                    "Weekly mentor code reviews + production deployment capstone.",
                    "",
                    "30s live instructor architecture walkthrough",
                    "compliant",
                    "160 qualified trials at $68 CPA (<= $85 limit).",
                ),
                make_row(
                    "CMP-005", "AD-005-2", "v1", "image", "AU", "active",
                    110000, 2640, 48, 5184.0, 14400.0,
                    "qualified_trials", 48, "cpa", 108.0,
                    "Level up your AI engineering career",
                    "Hands-on weekend labs for full-stack engineers.",
                    "Clean cohort schedule infographic",
                    "",
                    "compliant",
                    "CPA $108 exceeds $85 guardrail.",
                ),
                make_row(
                    "CMP-005", "AD-005-3", "v1", "copy", "SG", "low_sample",
                    14500, 377, 11, 715.0, 3300.0,
                    "qualified_trials", 11, "cpa", 65.0,
                    "Singapore AI engineering cohort applications open",
                    "Live APAC evening sessions with industry mentors.",
                    "APAC mentor portrait collage",
                    "",
                    "compliant",
                    "Only 11 conversions (< 30 min sample); hold reserve.",
                ),
            ],
            "expected_output": {
                "allocated_budget": 27000,
                "unallocated_budget": 18000,
                "ad_allocations": {"AD-005-1 (v1) @ US": 27000},
                "market_allocations": {"US": 27000},
                "blocked_ads": ["AD-005-2 (v1) @ AU"],
                "pending_ads": ["AD-005-3 (v1) @ SG"],
            },
        },
        # 6. Apparel Retailer: cheaper fulfilled orders while keeping return_rate <= 8%
        {
            "campaign_id": "CMP-006",
            "client_name": "KinetixRun",
            "campaign_name": "KinetixRun Carbon Trainer Drop",
            "industry": "Retail / Footwear",
            "objective": "Cheaper fulfilled orders while keeping returns <= 8%",
            "total_budget": 35000,
            "primary_metric": "cost_per_fulfilled_order",
            "optimization_direction": "min",
            "guardrail_metric": "return_rate",
            "guardrail_op": "<=",
            "guardrail_limit": 0.08,
            "min_sample_conversions": 35,
            "max_allocation_share": 0.60,
            "ads": [
                make_row(
                    "CMP-006", "AD-006-1", "v1", "image", "ES", "active",
                    140000, 4480, 110, 3190.0, 14300.0,
                    "cost_per_fulfilled_order", 29.0, "return_rate", 0.051,
                    "True-to-size marathon trainer with carbon plate",
                    "Includes exact foot-length cm sizing chart for fewer exchanges.",
                    "Side-profile shoe + sizing guide overlay",
                    "",
                    "compliant",
                    "Low return rate 5.1% and $29 cost per fulfilled order.",
                ),
                make_row(
                    "CMP-006", "AD-006-2", "v1", "video", "IT", "active",
                    128000, 3840, 85, 2890.0, 11050.0,
                    "cost_per_fulfilled_order", 34.0, "return_rate", 0.064,
                    "Built for tempo runs on Italian roads",
                    "Breathable engineered mesh with 30-day outdoor run guarantee.",
                    "",
                    "15s outdoor road running stride clip",
                    "compliant",
                    "Compliant IT video ad at $34 cost/order and 6.4% returns.",
                ),
            ],
            "expected_output": {
                "allocated_budget": 35000,
                "unallocated_budget": 0,
                "ad_allocations": {
                    "AD-006-1 (v1) @ ES": 21000,
                    "AD-006-2 (v1) @ IT": 14000,
                },
                "market_allocations": {"ES": 21000, "IT": 14000},
                "blocked_ads": [],
                "pending_ads": [],
            },
        },
    ]

    # Remaining 24 unlabeled campaigns across Retail, Software, FinTech, Health, Travel, Media
    unlabeled_templates = [
        ("VaultGuard", "Cybersecurity Software", 55000, "qualified_downloads", "max", "cost_per_download", "<=", 18.0, 25, 0.55, "version_vs_pending"),
        ("FreshBox", "Meal Kit Retail", 36000, "cost_per_fulfilled_order", "min", "return_rate", "<=", 0.08, 40, 0.60, "misleading_plus_clean"),
        ("GlacierWear", "Outdoor Retail", 42000, "cost_per_fulfilled_order", "min", "return_rate", "<=", 0.08, 35, 0.60, "all_clean_versions"),
        ("PayStream", "B2B Software", 70000, "qualified_trials", "max", "cpa", "<=", 130.0, 25, 0.50, "guardrail_breach_and_pending"),
        ("PetJoy", "Pet Care Retail", 28000, "cost_per_fulfilled_order", "min", "return_rate", "<=", 0.07, 45, 0.65, "all_blocked"),
        ("BrightNest", "Smart Home Retail", 48000, "cost_per_fulfilled_order", "min", "return_rate", "<=", 0.08, 30, 0.60, "misleading_plus_clean"),
        ("NoteFlow", "Productivity Software", 32000, "qualified_downloads", "max", "cost_per_download", "<=", 10.0, 30, 0.60, "all_clean_versions"),
        ("AeroFit", "Fitness Hardware", 52000, "cost_per_fulfilled_order", "min", "return_rate", "<=", 0.08, 25, 0.55, "version_vs_pending"),
        ("BrewCraft", "Beverage Retail", 24000, "cost_per_fulfilled_order", "min", "return_rate", "<=", 0.06, 40, 0.65, "guardrail_breach_and_pending"),
        ("MedBridge", "Telehealth App", 50000, "qualified_trials", "max", "complaint_rate", "<=", 0.02, 30, 0.60, "misleading_plus_clean"),
        ("PixelForge", "Creator Software", 38000, "qualified_downloads", "max", "cost_per_download", "<=", 12.5, 35, 0.60, "all_clean_versions"),
        ("UrbanRide", "E-Bike Retail", 44000, "cost_per_fulfilled_order", "min", "return_rate", "<=", 0.08, 25, 0.55, "version_vs_pending"),
        ("SolarGrid", "CleanTech LeadGen", 65000, "qualified_trials", "max", "cpa", "<=", 95.0, 30, 0.60, "misleading_plus_clean"),
        ("DataHarbor", "Cloud Data Software", 80000, "qualified_downloads", "max", "cost_per_download", "<=", 22.0, 20, 0.50, "guardrail_breach_and_pending"),
        ("LuxeLinen", "Home Textiles Retail", 27000, "cost_per_fulfilled_order", "min", "return_rate", "<=", 0.08, 35, 0.60, "version_vs_pending"),
        ("SwiftShip", "Logistics Software", 46000, "qualified_trials", "max", "cpa", "<=", 88.0, 25, 0.60, "all_clean_versions"),
        ("ZenSound", "Consumer Audio Retail", 54000, "cost_per_fulfilled_order", "min", "return_rate", "<=", 0.08, 40, 0.60, "misleading_plus_clean"),
        ("TerraGrow", "AgTech Hardware", 30000, "cost_per_fulfilled_order", "min", "return_rate", "<=", 0.07, 25, 0.65, "all_blocked"),
        ("CodePilot", "DevTools Software", 62000, "qualified_downloads", "max", "cost_per_download", "<=", 15.0, 25, 0.55, "all_clean_versions"),
        ("PulseTrack", "Wearables Retail", 45000, "cost_per_fulfilled_order", "min", "return_rate", "<=", 0.08, 35, 0.60, "misleading_plus_clean"),
        ("TradePulse", "WealthTech App", 58000, "funded_accounts", "max", "complaint_rate", "<=", 0.02, 30, 0.55, "version_vs_pending"),
        ("ChefTable", "Hospitality", 25000, "qualified_trials", "max", "cpa", "<=", 32.0, 30, 0.60, "all_clean_versions"),
        ("BioShield", "Home Security Retail", 41000, "cost_per_fulfilled_order", "min", "return_rate", "<=", 0.08, 30, 0.60, "guardrail_breach_and_pending"),
        ("SkyBound", "Travel Software", 33000, "qualified_downloads", "max", "cost_per_download", "<=", 9.5, 35, 0.60, "version_vs_pending"),
    ]

    market_triples = [
        ("US", "UK", "DE"),
        ("US", "CA", "AU"),
        ("UK", "FR", "NL"),
        ("US", "SG", "JP"),
        ("DE", "ES", "IT"),
    ]

    all_specs = list(validation_specs)
    for idx, tpl in enumerate(unlabeled_templates, start=7):
        cid = f"CMP-{idx:03d}"
        client, industry, budget, p_metric, p_dir, g_metric, g_op, g_lim, min_conv, max_share, pattern = tpl
        m1, m2, m3 = market_triples[idx % len(market_triples)]

        # Realistic baseline values based on metric type
        if p_dir == "min":
            good_p1, good_p2, bad_p = 28.0 + (idx % 7) * 3, 33.0 + (idx % 5) * 3, 24.0
        else:
            good_p1, good_p2, bad_p = 320 + idx * 5, 240 + idx * 4, 150 + idx * 2

        safe_g = round(g_lim * 0.65, 4)
        safe_g2 = round(g_lim * 0.78, 4)
        breach_g = round(g_lim * 1.65, 4)

        ads = []
        if pattern == "all_clean_versions":
            ads = [
                make_row(
                    cid, f"AD-{idx:03d}-1", "v1", "copy", m1, "active",
                    145000, 4350, min_conv + 55, 3600.0, 12500.0,
                    p_metric, good_p2, g_metric, safe_g2,
                    f"{client}: Clear value prop in {m1}",
                    "Transparent terms, sizing, and pricing disclosed upfront.",
                    "Clean product card with specs", "", "compliant",
                    "Solid baseline copy version.",
                ),
                make_row(
                    cid, f"AD-{idx:03d}-1", "v2", "video", m1, "active",
                    165000, 5610, min_conv + 90, 3900.0, 16800.0,
                    p_metric, good_p1, g_metric, safe_g,
                    f"See {client} in action ({m1})",
                    "Real customer walkthrough showing setup and accurate expectations.",
                    "", "20s product demo & benchmark clip", "compliant",
                    f"v2 video outperforms v1 copy on {p_metric} while protecting {g_metric}.",
                ),
                make_row(
                    cid, f"AD-{idx:03d}-2", "v1", "image", m2, "active",
                    132000, 3960, min_conv + 45, 3200.0, 11400.0,
                    p_metric, good_p2, g_metric, safe_g2,
                    f"{client} built for {m2}",
                    "Localized offer with transparent terms.",
                    f"Localized {m2} lifestyle hero banner", "", "compliant",
                    "Compliant secondary market creative.",
                ),
            ]
        elif pattern == "version_vs_pending":
            ads = [
                make_row(
                    cid, f"AD-{idx:03d}-1", "v1", "image", m1, "active",
                    150000, 4500, min_conv + 40, 3500.0, 11800.0,
                    p_metric, good_p2, g_metric, safe_g2,
                    f"{client} {m1} static hero",
                    "Standard feature highlights and clear pricing.",
                    "Studio product photo with specification badge", "", "compliant",
                    "v1 image meets guardrails.",
                ),
                make_row(
                    cid, f"AD-{idx:03d}-1", "v2", "video", m1, "active",
                    172000, 5848, min_conv + 75, 3750.0, 15400.0,
                    p_metric, good_p1, g_metric, safe_g,
                    f"{client} 15s live demo",
                    "Shows exact unboxing, specs, and pricing before click.",
                    "", "15s live feature + unboxing demonstration", "compliant",
                    "v2 video outperforms v1 image on primary metric.",
                ),
                make_row(
                    cid, f"AD-{idx:03d}-2", "v1", "copy", m2, "pending",
                    9500, 266, max(4, min_conv // 4), 290.0, 920.0,
                    p_metric, good_p2, g_metric, safe_g,
                    f"{client} launching in {m2}",
                    "Early localized pilot copy.",
                    "Simple launch announcement graphic", "", "compliant",
                    "Pending low-sample market; hold budget unallocated.",
                ),
            ]
        elif pattern == "misleading_plus_clean":
            ads = [
                make_row(
                    cid, f"AD-{idx:03d}-1", "v1", "image", m1, "active",
                    160000, 4800, min_conv + 65, 3800.0, 14600.0,
                    p_metric, good_p1, g_metric, safe_g,
                    f"{client}: verified performance & clear terms",
                    "Accurate spec sheet and transparent onboarding/return policy.",
                    "Unedited daylight product photograph", "", "compliant",
                    "Compliant winner under guardrail limit.",
                ),
                make_row(
                    cid, f"AD-{idx:03d}-2", "v1", "video", m2, "active",
                    255000, 18105, min_conv + 50, 3400.0, 12900.0,
                    p_metric, bad_p, g_metric, breach_g,
                    "Instant miracle results — 100% free with zero catch!",
                    "Exaggerated lifetime-free/instant-cure promise not matched on landing page.",
                    "", "15s clickbait hook video with misleading before/after overlay", "misleading_creative",
                    f"Highest clicks but misleading copy/video causes {g_metric}={breach_g} (> {g_lim}).",
                ),
                make_row(
                    cid, f"AD-{idx:03d}-3", "v1", "copy", m3, "low_sample",
                    11200, 302, max(5, min_conv // 3), 340.0, 1020.0,
                    p_metric, good_p2, g_metric, safe_g2,
                    f"Explore {client} in {m3}",
                    "Standard localized offer.",
                    "Clean regional badge card", "", "compliant",
                    "Low sample; pending additional conversions.",
                ),
            ]
        elif pattern == "guardrail_breach_and_pending":
            ads = [
                make_row(
                    cid, f"AD-{idx:03d}-1", "v1", "video", m1, "active",
                    148000, 4440, min_conv + 50, 3450.0, 13200.0,
                    p_metric, good_p1, g_metric, safe_g,
                    f"{client} proven workflow",
                    "Clear expectations and transparent pricing.",
                    "", "20s real customer workflow clip", "compliant",
                    "Passes primary metric and guardrail.",
                ),
                make_row(
                    cid, f"AD-{idx:03d}-2", "v1", "image", m2, "active",
                    112000, 2688, min_conv + 15, 3900.0, 8200.0,
                    p_metric, good_p2, g_metric, breach_g,
                    f"{client} for {m2} teams",
                    "Standard promotional offer.",
                    "Generic stock team photo", "", "compliant",
                    f"Breaches {g_metric} limit ({breach_g} vs {g_lim}).",
                ),
                make_row(
                    cid, f"AD-{idx:03d}-3", "v1", "copy", m3, "pending",
                    8200, 205, 5, 195.0, 560.0,
                    p_metric, good_p2, g_metric, safe_g2,
                    f"{client} {m3} pilot",
                    "Early pilot test.",
                    "Simple regional offer card", "", "compliant",
                    "Pending sample threshold.",
                ),
            ]
        else:  # all_blocked
            ads = [
                make_row(
                    cid, f"AD-{idx:03d}-1", "v1", "video", m1, "active",
                    235000, 16920, min_conv + 35, 3200.0, 11200.0,
                    p_metric, bad_p, g_metric, breach_g,
                    "Guaranteed overnight results — zero risk!",
                    "Unsubstantiated claim triggers high returns/complaints.",
                    "", "15s exaggerated claim reel", "misleading_creative",
                    f"Misleading claim breaches {g_metric} ({breach_g} > {g_lim}).",
                ),
                make_row(
                    cid, f"AD-{idx:03d}-2", "v1", "image", m2, "active",
                    98000, 2156, min_conv + 12, 3700.0, 7400.0,
                    p_metric, good_p2, g_metric, breach_g,
                    f"{client} {m2} offer",
                    "Standard product offer.",
                    "Static product shot", "", "compliant",
                    f"Fails {g_metric} limit ({breach_g} > {g_lim}).",
                ),
            ]

        all_specs.append(
            {
                "campaign_id": cid,
                "client_name": client,
                "campaign_name": f"{client} Growth Campaign",
                "industry": industry,
                "objective": f"Optimize {p_metric.replace('_', ' ')} ({p_dir}) with {g_metric} {g_op} {g_lim}",
                "total_budget": budget,
                "primary_metric": p_metric,
                "optimization_direction": p_dir,
                "guardrail_metric": g_metric,
                "guardrail_op": g_op,
                "guardrail_limit": g_lim,
                "min_sample_conversions": min_conv,
                "max_allocation_share": max_share,
                "ads": ads,
            }
        )

    for spec in all_specs:
        cid = spec["campaign_id"]
        briefs.append(
            {
                "campaign_id": cid,
                "client_name": spec["client_name"],
                "campaign_name": spec["campaign_name"],
                "industry": spec["industry"],
                "objective": spec["objective"],
                "total_budget": spec["total_budget"],
                "primary_metric": spec["primary_metric"],
                "optimization_direction": spec["optimization_direction"],
                "guardrail_metric": spec["guardrail_metric"],
                "guardrail_op": spec["guardrail_op"],
                "guardrail_limit": spec["guardrail_limit"],
                "min_sample_conversions": spec["min_sample_conversions"],
                "max_allocation_share": spec["max_allocation_share"],
            }
        )
        for ad in spec["ads"]:
            perf_rows.append(
                {
                    "campaign_id": ad["campaign_id"],
                    "ad_id": ad["ad_id"],
                    "version": ad["version"],
                    "format": ad["format"],
                    "market": ad["market"],
                    "status": ad["status"],
                    "impressions": ad["impressions"],
                    "clicks": ad["clicks"],
                    "ctr": ad["ctr"],
                    "conversions": ad["conversions"],
                    "spend": ad["spend"],
                    "revenue": ad["revenue"],
                    "cpa": ad["cpa"],
                    "roas": ad["roas"],
                    "primary_metric": ad["primary_metric"],
                    "primary_value": ad["primary_value"],
                    "guardrail_metric": ad["guardrail_metric"],
                    "guardrail_value": ad["guardrail_value"],
                    "creative_id": ad["creative_id"],
                }
            )
            creatives.append(
                {
                    "campaign_id": ad["campaign_id"],
                    "creative_id": ad["creative_id"],
                    "ad_id": ad["ad_id"],
                    "version": ad["version"],
                    "format": ad["format"],
                    "market": ad["market"],
                    "headline": ad["headline"],
                    "copy": ad["copy"],
                    "image_brief": ad["image_brief"],
                    "video_script": ad["video_script"],
                    "compliance_flag": ad["compliance_flag"],
                    "notes": ad["notes"],
                }
            )

        req = {
            "request_id": f"REQ-{cid.split('-')[1]}",
            "campaign_id": cid,
            "prompt": (
                f"Review budget for {spec['campaign_name']} ({cid}, total ${spec['total_budget']:,}). "
                f"Objective: {spec['objective']}. Inspect ad versions (copy/image/video), choose which "
                f"ads and markets to fund, propose creative edits or tests, leave unsupported spend "
                f"unallocated, and explain what evidence would change the plan."
            ),
        }
        if "expected_output" in spec:
            req["expected_output"] = spec["expected_output"]
        requests.append(req)

    (DATA_DIR / "client_briefs.json").write_text(json.dumps(briefs, indent=2), encoding="utf-8")
    (DATA_DIR / "creatives.json").write_text(json.dumps(creatives, indent=2), encoding="utf-8")
    (DATA_DIR / "marketing_requests.json").write_text(json.dumps(requests, indent=2), encoding="utf-8")

    fieldnames = [
        "campaign_id", "ad_id", "version", "format", "market", "status",
        "impressions", "clicks", "ctr", "conversions", "spend", "revenue",
        "cpa", "roas", "primary_metric", "primary_value", "guardrail_metric",
        "guardrail_value", "creative_id",
    ]
    with (DATA_DIR / "performance_metrics.csv").open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(perf_rows)

    print(f"Generated {len(briefs)} briefs, {len(perf_rows)} ad-version rows, {len(creatives)} creatives, {len(requests)} requests.")


if __name__ == "__main__":
    build_dataset()
