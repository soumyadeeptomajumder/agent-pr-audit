# Auditing AI-Agent Pull Requests: Three Methodological Traps in Measuring Code Quality, Review Scrutiny, and Rework

An empirical software engineering study of **368 repository-matched, code-changing Python pull requests** (179 AI-Agent vs. 189 Human) from **AIDev (v3)**—combining static AST analysis, strict delta-only Type-2 clone detection, API-based line-level SZZ attribution, manual diff auditing, and within-repository confounding controls.

## Core Contribution: Three Measurement Traps Exposed

Naive benchmark comparisons of AI coding agents against humans routinely produce misleading signals. Progressively tightening our measurement methodology overturned three apparent effects:

| Methodological Trap | Naive Finding | Rigorous Fix Applied | Corrected Finding |
| :--- | :--- | :--- | :--- |
| **1. Post-PR Clone Attribution** | OpenAI Codex looked 8.7× higher in Type-2 clones ($p = 0.0515$, $n=125$) | Strict delta-only AST subtraction (`after - before`) at $n=368$ | Artifact vanished: **0.01 vs. 0.03** clones/PR ($p = 0.7943$) |
| **2. File-Level 30-Day Rework** | 37.8% Agent vs. 42.8% Human bug-fix incidence ($n=352$) | Strict line-modified SZZ attribution + style-commit filtering | ~70% was unrelated file churn; true line-level rework is **12.2% vs. 11.7%** ($p = 1.00$) |
| **3. Pooled-Human Baseline** | Four $p < 0.05$ review gaps (e.g., Copilot 3× comments, $p = 0.0266$; Codex 5.4× faster merge, $p = 0.0018$) | **Same-repository matching** (`step9_within_repo.py`) + patch-size check | **All four lose significance ($p > 0.07$):** Copilot's comment gap drops from $d=+0.24$ to **$d=+0.01$ ($p=0.9258$)** inside `mlflow`/`azure-sdk`; Codex's fast merges reflect both fast host repos and **3× smaller patches** (16.5 vs. 47.0 lines, $p=0.0549$) |

![Agent vs Human Overview](results/fig1_agent_vs_human.png)
![Inter-Agent Divergence](results/fig2_agent_divergence.png)
![File-Level vs SZZ Line-Level Attribution](results/fig3_file_vs_szz_rework.png)

## Within-Repository Comparison (Controlling for Repo Culture)

Comparing each major agent **strictly against human PRs inside the exact same repositories** reveals how strongly host-project norms drive observed metrics:

| Agent vs. Same-Repo Humans | Shared Repos | Includes Tests | Median Merge (hrs) | Mean Comments | Median Prod Lines | 30d SZZ Exact |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **OpenAI Codex** ($n=68$ vs. $75$) | 10 (`enrichmcp`, `julep`, `AutoGPT`...) | 35.3% vs. 50.7% ($p=0.091$) | 0.82 vs. 2.22 ($p=0.104$) | 0.87 vs. 1.60 ($p=0.363$) | 16.5 vs. 47.0 ($p=0.055$) | 16.4% vs. 9.9% ($p=0.315$) |
| **Devin** ($n=66$ vs. $68$) | 6 (`crewAI`, `marimo`, `airbyte`...) | 68.2% vs. 55.9% ($p=0.158$) | 8.07 vs. 5.37 ($p=0.309$) | 1.36 vs. 1.32 ($p=0.903$) | 23.0 vs. 36.0 ($p=0.820$) | 9.7% vs. 16.9% ($p=0.300$) |
| **Copilot** ($n=25$ vs. $39$) | 2 (`mlflow`, `azure-sdk`) | 36.0% vs. 61.5% ($p=0.072$) | 4.04 vs. 15.51 ($p=0.130$) | 5.80 vs. 3.69 ($p=0.926$) | 9.0 vs. 17.0 ($p=0.210$) | 4.3% vs. 5.4% ($p=1.000$) |

*Directional patterns remain worth monitoring at larger scale: Codex merges faster and with fewer comments in 6/9 shared repos (with ≥2 PRs each) and has lower test rates alongside higher exact SZZ rework (16.4% vs. 9.9%), while Devin includes tests more often in 5/6 shared repos and achieves lower exact SZZ rework (9.7% vs. 16.9%).*

## Qualitative Diff Audit: What Actually Broke

Manual inspection of confirmed strict-SZZ bug-fix diffs reveals four concrete defect archetypes escaping review:

| Failure Archetype | Pull Request (Agent) | Review Context | Root Cause Confirmed in Fix Diff |
| :--- | :--- | :--- | :--- |
| **Over-Defensive Control Flow** | `stanfordnlp/dspy#8318` (Codex) | 0.17h, 2 comments, 0 tests | Added `except TypeError: return []`, silently aborting recursive nested-type extraction in Python 3.10 (fixed in `#8320` via `pass`). |
| **Missing Domain Edge Case** | `marimo-team/marimo#3467` (Devin) | 6.77h, 0 comments, **tests=1** | Happy-path tests missed timezone-aware `Datetime` columns in Narwhals/Polars sampling (fixed in `#3584` via `.dt.replace_time_zone(None)`). |
| **Packaging Contract Violation** | `Azure/azure-sdk-for-python#41852` (Copilot) | 316h, **18 comments**, **tests=1** | Exported lazy-loaded converter symbols into `__all__`, breaking SDK lazy-import conventions (removed in `#42313`). |
| **Untested Endpoint Omission** | `featureform/enrichmcp#91` (Codex) | 0.08h, 0 comments, 0 tests | Omitted `/mcp` route from `http://localhost:8000` in HTTP example client (fixed in `#92`). |

## Pipeline Structure

- `step1_explore.py` — Filters `hao-li/AIDev@v3` to 98 shared Python repositories (918 merged Agent PRs, 1,007 merged Human PRs).
- `step2_profile.py` — Joins task-type labels (`feat`, `fix`, `refactor`, etc.) and profiles merge latency across repositories.
- `step3_analyze_code.py` — Phase 1 pilot static AST analyzer ($n = 125$).
- `step3_v2_scaled.py` — Phase 2 scaled analyzer ($n = 368$) with strict delta-only Type-2 clone attribution and checkpointing.
- `step4_visualize.py` — Computes pooled Mann-Whitney U tests, Cliff's Delta effect sizes, and generates Figure 1.
- `step5_survival_and_agents.py` — Tracks 30-day post-merge file-level commits on production files and generates Figure 2.
- `step6_case_studies.py` — Runs global per-agent Fisher's Exact / Mann-Whitney U tests and extracts qualitative PR candidates.
- `step7_szz_attribution.py` — Runs API-based lightweight SZZ (hunk-proximity and strict line-modified attribution) across 352 PRs and generates Figure 3.
- `step8_qualitative_audit.py` — Filters style/lint SZZ noise and fetches exact before/after bug-fix diffs for manual classification.
- `step9_within_repo.py` — Controls for repository confounding and patch size by matching each agent strictly to same-repository human PRs.

## Full Technical Report

See [`REPORT.md`](REPORT.md) for the complete technical write-up, global vs. within-repository statistical tables, qualitative diff taxonomy, and threats to validity.