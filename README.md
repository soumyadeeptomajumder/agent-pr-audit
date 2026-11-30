# Auditing AI-Agent Pull Requests: Review Scrutiny, Maintainability, and 30-Day Rework

An empirical software engineering study comparing merged Python pull requests authored by AI coding agents (Devin, OpenAI Codex, Copilot, Cursor, Claude Code) against repository-matched human pull requests using the **AIDev (v3)** benchmark and live GitHub commit history.

## Key Empirical Findings (n = 125 Balanced Python PRs)

1. **The Aggregate Paradox:** Pooling all AI coding agents together (66 Agent vs. 59 Human code-changing PRs) masks major behavioral differences, yielding no statistically significant gap across static metrics ($p > 0.18$).
2. **The Rubber-Stamp Effect in OpenAI Codex ($n = 19$):** Maintainers merge Codex PRs significantly faster than human PRs (median **0.24 hrs vs. 5.68 hrs**, $p = 0.0001$, Cliff's $d = -0.61$, *large*) with significantly fewer inline review comments (**0.26 vs. 1.86**, $p = 0.0107$, Cliff's $d = -0.33$, *medium*), alongside borderline drops in test inclusion (**26.3% vs. 52.5%**, $p = 0.0643$).
3. **High Test Inclusion Does Not Prevent Post-Merge Churn:** Across 121 PRs modifying production Python files, **47.7%** of AI-agent PRs had modified files requiring bug-fix commits within 30 days versus **35.7%** for humans ($p = 0.1862$). Devin included tests at the highest rate among major groups (**64.5%**), yet exhibited the steepest maintainability drop (**-1.39 vs. -0.49**) and a **48.4%** 30-day bug-fix incidence.

![Agent vs Human Overview](results/fig1_agent_vs_human.png)
![Inter-Agent Divergence](results/fig2_agent_divergence.png)

## Notable Case Studies

| Category | Pull Request | Observation |
| :--- | :--- | :--- |
| Rubber-Stamped Merge | `Significant-Gravitas/AutoGPT#10064` (Codex) | Merged in **0.3 min**, 0 comments, 0 tests -> 2 bug-fix commits within 30 days |
| Maintainability Drop | `crewAIInc/crewAI#1899` (Devin) | Maintainability Index delta **-8.24** despite unit tests -> 2 bug-fix commits within 30 days |
| Code Duplication | `Significant-Gravitas/AutoGPT#9968` (Codex) | 2 Type-2 normalized AST clones in 61 added production lines |

## Pipeline Structure

- `step1_explore.py` — Filters `hao-li/AIDev@v3` to 98 shared Python repositories (918 merged Agent PRs, 1,007 merged Human PRs).
- `step2_profile.py` — Joins task-type labels (`feat`, `fix`, `refactor`, etc.) and profiles merge latency across repositories.
- `step3_analyze_code.py` — Fetches pre/post-merge Python source files via GitHub API and computes cyclomatic complexity (`radon`), Maintainability Index, AST assertion density, and Type-2 clones.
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

# Set a read-only GitHub token to run the full study (optional for pilot mode)
# PowerShell: $env:GITHUB_TOKEN = "your_token"
python step3_analyze_code.py
python step4_visualize.py
python step5_survival_and_agents.py
python step6_case_studies.py