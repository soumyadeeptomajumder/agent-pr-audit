# Auditing AI-Agent Pull Requests: Review Scrutiny, Maintainability, and 30-Day Rework

An empirical software engineering study comparing **368 repository-matched, code-changing Python pull requests** (179 AI-Agent vs. 189 Human) across open-source projects from the **AIDev (v3)** benchmark and live GitHub commit history.

## Key Empirical Findings (Phase 2, n = 368 Python PRs)

Disaggregating AI coding agents by tool reveals **four statistically significant behavioral divergences** ($p < 0.05$) against repository-matched human baselines—centered on **review governance and testing discipline** rather than post-merge code rot:

1. **OpenAI Codex ($n = 68$) Receives Significantly Less Scrutiny and Fewer Tests:**
   - **Test Inclusion:** **35.3%** vs. **54.0%** for humans ($p = 0.0107$, Fisher's Exact).
   - **Merge Latency:** Median **0.82 hrs** (~49 min) vs. **4.46 hrs** for humans ($p = 0.0018$, Cliff's $d = -0.26$, *small*).
   - **Inline Review Comments:** Mean **0.87** vs. **1.88** for humans ($p = 0.0106$, Cliff's $d = -0.18$, *small*).
2. **GitHub Copilot ($n = 25$) Triggers 3× More Code Review Than Humans:**
   - Mean **5.80 inline review comments** per PR vs. **1.88** for humans ($p = 0.0266$, Cliff's $d = +0.24$, *small*)—nearly **6.7× more scrutiny** than OpenAI Codex.
3. **Devin ($n = 66$) Tests More Frequently Than Humans:**
   - **68.2%** of Devin PRs include unit tests vs. **54.0%** for humans ($p = 0.0595$), with longer median merge times (**8.07 hrs**).
4. **No Elevated Code Duplication or 30-Day File Rework at Scale:**
   - After enforcing strict **delta-only Type-2 AST clone detection** (excluding pre-existing duplicates), newly introduced clones are rare across all major groups (**0.01–0.03** per PR; all $p > 0.27$).
   - Across 352 PRs touching production `.py` files, 30-day file-level bug-fix incidence does not exceed humans (**42.8%** Human vs. **41.9%** Devin, **34.3%** Codex, **30.4%** Copilot; all $p > 0.24$).

![Agent vs Human Overview](results/fig1_agent_vs_human.png)
![Inter-Agent Divergence](results/fig2_agent_divergence.png)

## Summary Table by Author Group

| Author Group | PRs ($n$) | Median Merge (hrs) | Mean Comments | Includes Tests | Mean MI Delta | New Type-2 Clones | 30d Bug-Fix Rate* |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Human (Baseline)** | 189 (180) | 4.46 | 1.88 | 54.0% | -0.58 | 0.03 | 42.8% |
| **OpenAI Codex** | 68 (67) | **0.82*** | **0.87*** | **35.3%*** | -0.55 | 0.01 | 34.3% |
| **Devin** | 66 (62) | 8.07 | 1.36 | 68.2% | -1.01 | 0.03 | 41.9% |
| **Copilot** | 25 (23) | 4.04 | **5.80*** | 36.0% | -0.38 | 0.00 | 30.4% |
| **Cursor** | 11 (11) | 2.86 | 2.27 | 45.5% | -6.58 | 0.18 | 27.3% |
| **Claude Code** | 9 (9) | 3.94 | 2.11 | 55.6% | -0.00 | 0.00 | 66.7% |

*\*Parentheses show PRs modifying production `.py` files tracked for 30-day follow-up commits ($n = 352$). Bold values with `*` denote statistically significant differences vs. Human ($p < 0.05$).*

## Notable Case Studies

| Category | Pull Request | Observation |
| :--- | :--- | :--- |
| Rubber-Stamped Merge | `Significant-Gravitas/AutoGPT#10064` (Codex) | Merged in **0.3 min**, 0 comments, 0 tests -> 2 bug-fix commits within 30 days |
| Rubber-Stamped Merge | `567-labs/instructor#1677` (Codex) | Merged in **0.6 min**, 0 comments, 0 tests -> 1 bug-fix commit within 30 days |
| Maintainability Drop | `crewAIInc/crewAI#1899` (Devin) | Maintainability Index delta **-8.24** despite unit tests -> 2 bug-fix commits within 30 days |
| Newly Introduced Clones | `AgentOps-AI/agentops#1156` (Cursor) | **2 new Type-2 clones** introduced inside a 949-line patch |

## Pipeline Structure

- `step1_explore.py` — Filters `hao-li/AIDev@v3` to 98 shared Python repositories (918 merged Agent PRs, 1,007 merged Human PRs).
- `step2_profile.py` — Joins task-type labels (`feat`, `fix`, `refactor`, etc.) and profiles merge latency across repositories.
- `step3_analyze_code.py` — Phase 1 pilot/baseline static AST analyzer ($n = 125$).
- `step3_v2_scaled.py` — Phase 2 scaled analyzer ($n = 368$) with strict delta-only Type-2 clone attribution and checkpointing.
- `step4_visualize.py` — Computes Mann-Whitney U tests, Cliff's Delta effect sizes, and generates Figure 1.
- `step5_survival_and_agents.py` — Tracks 30-day post-merge follow-up and bug-fix commits on modified production files and generates Figure 2.
- `step6_case_studies.py` — Runs per-agent Fisher's Exact / Mann-Whitney U tests and extracts qualitative PR examples.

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
```

## Full Technical Report

See [`REPORT.md`](REPORT.md) for the complete technical write-up, methodology, Phase 1-to-Phase 2 methodological audit, and threats to validity.