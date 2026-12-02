# Auditing AI-Agent Pull Requests: Review Polarization, SZZ Line-Level Rework, and Failure Modes

An empirical software engineering study comparing **368 repository-matched, code-changing Python pull requests** (179 AI-Agent vs. 189 Human) from the **AIDev (v3)** benchmark using static AST analysis, strict delta-only Type-2 clone detection, API-based line-level SZZ fault attribution, and manual diff auditing.

## Key Empirical Findings (n = 368 Python PRs)

1. **Review Governance Is Sharply Polarized Across Agents ($p < 0.05$):**
   - **OpenAI Codex ($n = 68$)** is fast-tracked with significantly less scrutiny and fewer tests than humans: median merge **0.82 hrs vs. 4.46 hrs** ($p = 0.0018$, Cliff's $d = -0.26$), mean comments **0.87 vs. 1.88** ($p = 0.0106$, $d = -0.18$), and test inclusion **35.3% vs. 54.0%** ($p = 0.0107$).
   - **GitHub Copilot ($n = 25$)** triggers **3× more inline review comments** than humans (**5.80 vs. 1.88**, $p = 0.0266$, $d = +0.24$)—nearly **6.7×** Codex's review intensity.
   - **Devin ($n = 66$)** submits unit tests most frequently (**68.2% vs. 54.0%**, $p = 0.0595$) with longer review cycles (median **8.07 hrs**).
2. **File-Level Rework Metrics Overestimate True Faults by ~3× (Line-Level SZZ, $n = 352$):**
   - Upgrading from naive file-level 30-day bug-fix tracking to strict **line-modified SZZ** drops rework incidence from **42.8% → 11.7%** for Humans and **37.8% → 12.2%** for pooled AI Agents ($p = 1.0000$).
   - Once file-level noise is removed, exact SZZ rework across the three major agents tracks the inverse of review scrutiny: **Copilot (4.3%) < Devin (9.7%) < Human (11.7%) < OpenAI Codex (16.4%)** (directional; individual pairwise $p > 0.39$).
3. **No Elevated Code Duplication Under Strict Delta-Only Attribution:**
   - Subtracting pre-existing file clones eliminates a Phase 1 measurement artifact; newly introduced Type-2 clones are rare across all major groups (**0.00–0.03** per PR, all $p > 0.27$).

![Agent vs Human Overview](results/fig1_agent_vs_human.png)
![Inter-Agent Divergence](results/fig2_agent_divergence.png)
![File-Level vs SZZ Line-Level Attribution](results/fig3_file_vs_szz_rework.png)

## Summary Table by Author Group

| Author Group | PRs ($n$) | Median Merge (hrs) | Mean Comments | Includes Tests | Mean MI Delta | New Clones | 30d File Bug-Fix* | 30d SZZ Exact* |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Human (Baseline)** | 189 (180) | 4.46 | 1.88 | 54.0% | -0.58 | 0.03 | 42.8% | 11.7% |
| **OpenAI Codex** | 68 (67) | **0.82*** | **0.87*** | **35.3%*** | -0.55 | 0.01 | 34.3% | 16.4% |
| **Devin** | 66 (62) | 8.07 | 1.36 | 68.2% | -1.01 | 0.03 | 41.9% | 9.7% |
| **Copilot** | 25 (23) | 4.04 | **5.80*** | 36.0% | -0.38 | 0.00 | 30.4% | 4.3% |
| **Cursor** | 11 (11) | 2.86 | 2.27 | 45.5% | -6.58 | 0.18 | 27.3% | 9.1% |
| **Claude Code** | 9 (9) | 3.94 | 2.11 | 55.6% | -0.00 | 0.00 | 66.7% | 22.2% |

*\*Parentheses show PRs modifying production `.py` files tracked for 30-day SZZ attribution ($n = 352$). Bold values with `*` denote statistically significant differences vs. Human ($p < 0.05$).*

## Qualitative Audit: What Actually Broke

Manual inspection of confirmed line-level SZZ bug-fix diffs reveals four distinct failure archetypes:

| Failure Archetype | Pull Request (Agent) | Review Context | Root Cause Confirmed in Fix Diff |
| :--- | :--- | :--- | :--- |
| **Over-Defensive Control Flow** | `stanfordnlp/dspy#8318` (Codex) | 0.17h, 2 comments, 0 tests | Added `except TypeError: return []`, silently short-circuiting recursive nested-type extraction in Python 3.10 (fixed in `#8320` via `pass`). |
| **Missing Domain Edge Case** | `marimo-team/marimo#3467` (Devin) | 6.77h, 0 comments, **tests=1** | Happy-path tests missed timezone-aware `Datetime` columns in Narwhals/Polars sampling (fixed in `#3584` via `.dt.replace_time_zone(None)`). |
| **Packaging Contract Violation** | `Azure/azure-sdk-for-python#41852` (Copilot) | 316h, **18 comments**, **tests=1** | Exported lazy-loaded converter symbols into `__all__`, breaking SDK lazy-import conventions (removed in `#42313`). |
| **Untested Endpoint Omission** | `featureform/enrichmcp#91` (Codex) | 0.08h, 0 comments, 0 tests | Omitted `/mcp` route from `http://localhost:8000` in HTTP example client (fixed in `#92`). |

## Pipeline Structure

- `step1_explore.py` — Filters `hao-li/AIDev@v3` to 98 shared Python repositories (918 merged Agent PRs, 1,007 merged Human PRs).
- `step2_profile.py` — Joins task-type labels (`feat`, `fix`, `refactor`, etc.) and profiles merge latency across repositories.
- `step3_analyze_code.py` — Phase 1 pilot static AST analyzer ($n = 125$).
- `step3_v2_scaled.py` — Phase 2 scaled analyzer ($n = 368$) with strict delta-only Type-2 clone attribution and checkpointing.
- `step4_visualize.py` — Computes Mann-Whitney U tests, Cliff's Delta effect sizes, and generates Figure 1.
- `step5_survival_and_agents.py` — Tracks 30-day post-merge file-level commits on production files and generates Figure 2.
- `step6_case_studies.py` — Runs per-agent Fisher's Exact / Mann-Whitney U tests and extracts qualitative PR candidates.
- `step7_szz_attribution.py` — Runs API-based lightweight SZZ (hunk-proximity and strict line-modified attribution) across 352 PRs and generates Figure 3.
- `step8_qualitative_audit.py` — Filters style/lint SZZ noise and fetches exact before/after bug-fix diffs for manual classification.

## How to Reproduce

```bash
python -m venv venv
# Windows PowerShell: .\venv\Scripts\Activate.ps1
# Mac/Linux: source venv/bin/activate
pip install -r requirements.txt

python step1_explore.py
python step2_profile.py

# Set a read-only GitHub token (PowerShell: $env:GITHUB_TOKEN = "your_token")
python step3_v2_scaled.py
python step4_visualize.py
python step5_survival_and_agents.py
python step6_case_studies.py
python step7_szz_attribution.py
python step8_qualitative_audit.py
```

## Full Technical Report

See [`REPORT.md`](REPORT.md) for the complete technical write-up, methodological audits (delta-only clones and line-level SZZ), qualitative diff taxonomy, and threats to validity.