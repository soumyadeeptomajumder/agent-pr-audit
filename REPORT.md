# Beware the Naive Baseline: Repository Confounding, Line-Level SZZ Rework, and Failure Modes in AI-Agent Python Pull Requests

## 1. Abstract
Empirical evaluations of autonomous AI coding agents frequently compare individual tools against pooled human baselines, count post-PR code clones without subtracting pre-existing duplicates, and measure post-merge defects via coarse file-level commit churn. Using **368 repository-matched, code-changing Python pull requests** (179 AI-agent, 189 human) from the AIDev (v3) benchmark, we demonstrate how all three methodological shortcuts distort conclusions. First, enforcing **strict delta-only Type-2 AST clone subtraction** eliminates a preliminary OpenAI Codex clone spike ($p = 0.0515 \rightarrow p = 0.7943$). Second, replacing file-level 30-day bug-fix tracking ($n = 352$) with **API-based line-level SZZ attribution** shows that file-level churn overestimates true faults by **~3×** (42.8% → 11.7% for humans; 37.8% → 12.2% for pooled agents, $p = 1.0000$). Third, while comparing agents against the global human pool produces **four statistically significant governance gaps ($p < 0.05$)**—including 3× more review comments for GitHub Copilot ($p = 0.0266$) and 5.4× faster merges for OpenAI Codex ($p = 0.0018$)—restricting comparisons to **same-repository human baselines** collapses every significant effect ($p > 0.07$). Copilot's review-comment gap disappears completely inside `mlflow` and `azure-sdk-for-python` (Cliff's $d = +0.24 \rightarrow +0.01$, $p = 0.9258$), while Codex's rapid merges largely reflect fast-moving host repositories and **3× smaller patches** (median 16.5 vs. 47.0 lines, $p = 0.0549$). Finally, manual diff auditing of confirmed strict-SZZ faults exposes four concrete failure archetypes—from over-defensive early returns breaking recursion (`stanfordnlp/dspy#8318`) to timezone edge cases (`marimo#3467`) and SDK lazy-import violations (`azure-sdk-for-python#41852`).

## 2. Research Questions
- **RQ1 (Static Quality & Delta Clones):** Do merged Python PRs from individual AI coding agents differ from human PRs in Maintainability Index change, strictly newly introduced Type-2 clones, and unit test inclusion?
- **RQ2 (Global vs. Within-Repository Review Governance):** Do apparent per-agent differences in merge latency and inline review scrutiny persist after controlling for repository culture and patch size?
- **RQ3 (Line-Level Stability & Failure Modes):** How much noise do file-level 30-day rework metrics introduce relative to line-level SZZ attribution, and what concrete bug archetypes escape review?

## 3. Methodology
1. **Task-Controlled Paired Dataset:** From `hao-li/AIDev@v3` (2,807 repositories; 33,596 agent PRs; 6,618 human PRs), we isolated 98 shared Python repositories containing both merged AI-agent PRs ($n = 918$) and merged human PRs ($n = 1,007$). Restricting to `fix`, `feat`, and `refactor` tasks and pairing equal counts of agent and human PRs per repository yielded **368 PRs modifying Python source files** (179 Agent: 68 OpenAI Codex, 66 Devin, 25 Copilot, 11 Cursor, 9 Claude Code; 189 Human).
2. **Static AST & Strict Delta-Only Clones:** Pre-merge (`base`) and post-merge (`merge_commit`) Python snapshots were analyzed separately for production vs. test files using `radon` (Cyclomatic Complexity and Maintainability Index) and normalized function ASTs ($\ge 4$ statements, masked identifiers) for Type-2 clones:
   $$\text{New Clones} = \sum_{h} \max\Big(0,\; (\text{after}[h] - 1) - \max(0,\, \text{before}[h] - 1)\Big)$$
3. **File-Level vs. API-Based Line-Level SZZ Tracking:** Across **352 PRs** touching production `.py` files (172 Agent, 180 Human), we collected non-merge bug-fix/revert commits touching the top three modified production files within 30 days of merge, then parsed unified diff patches to evaluate two stricter tiers: **SZZ Hunk-Proximity** ($\pm 2$ lines around PR additions) and **SZZ Strict Line-Modified** (non-trivial code line $\ge 12$ chars added by the PR explicitly modified or deleted in a follow-up bug-fix commit).
4. **Within-Repository Confounding Control (`step9_within_repo.py`):** Because individual agents cluster in distinct repositories, we re-ran all hypothesis tests (two-sided Mann-Whitney U with Cliff's Delta $d$, and two-sided Fisher's Exact at $\alpha = 0.05$) comparing each major agent ($n \ge 25$) strictly against human PRs from the exact same shared repositories, alongside patch size (`prod_lines_added`) and per-repository directional consistency.

## 4. Empirical Results

### 4.1 Global Pooled-Human Baseline ($n = 368$ / $n_{\text{surv}} = 352$)
| Author Group | $n$ ($n_{\text{surv}}$) | Median Merge (hrs) | Mean Comments | Includes Tests | Mean MI Delta | New Clones | 30d File Bug-Fix | 30d SZZ Exact |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Human (All Repos)** | 189 (180) | 4.46 | 1.88 | 54.0% | -0.58 | 0.03 | 42.8% | 11.7% |
| **OpenAI Codex** | 68 (67) | **0.82 ($p=0.0018^*$)** | **0.87 ($p=0.0106^*$)** | **35.3% ($p=0.0107^*$)** | -0.55 | 0.01 | 34.3% | 16.4% |
| **Devin** | 66 (62) | 8.07 ($p=0.11$) | 1.36 ($p=0.84$) | 68.2% ($p=0.060$) | -1.01 | 0.03 | 41.9% | 9.7% |
| **Copilot** | 25 (23) | 4.04 ($p=0.70$) | **5.80 ($p=0.0266^*$)** | 36.0% ($p=0.13$) | -0.38 | 0.00 | 30.4% | 4.3% |
| **Cursor** | 11 (11) | 2.86 | 2.27 | 45.5% | -6.58 | 0.18 | 27.3% | 9.1% |
| **Claude Code** | 9 (9) | 3.94 | 2.11 | 55.6% | -0.00 | 0.00 | 66.7% | 22.2% |

*In this unstratified comparison, four metrics cross $p < 0.05$ (marked `*`), suggesting dramatic review polarization between Codex and Copilot.*

### 4.2 Within-Repository Confounding Check (Same-Repo Human Baselines)
| Agent vs. Same-Repo Humans | Shared Repos ($k \ge 2$ PRs) | Includes Tests | Median Merge (hrs) | Mean Comments | Median Prod Lines | 30d SZZ Exact |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **OpenAI Codex** ($n=68$ vs. $75$) | 10 ($k=9$) | 35.3% vs. 50.7% ($p=0.0908$) | 0.82 vs. 2.22 ($p=0.1037$, $d=-0.16$) | 0.87 vs. 1.60 ($p=0.3628$, $d=-0.07$) | 16.5 vs. 47.0 ($p=0.0549$, $d=-0.19$) | 16.4% vs. 9.9% ($p=0.3152$) |
| **Devin** ($n=66$ vs. $68$) | 6 ($k=6$) | 68.2% vs. 55.9% ($p=0.1581$) | 8.07 vs. 5.37 ($p=0.3092$, $d=+0.10$) | 1.36 vs. 1.32 ($p=0.9025$, $d=+0.01$) | 23.0 vs. 36.0 ($p=0.8204$, $d=+0.02$) | 9.7% vs. 16.9% ($p=0.2999$) |
| **Copilot** ($n=25$ vs. $39$) | 2 ($k=2$) | 36.0% vs. 61.5% ($p=0.0723$) | 4.04 vs. 15.51 ($p=0.1301$, $d=-0.23$) | 5.80 vs. 3.69 ($p=0.9258$, $d=+0.01$) | 9.0 vs. 17.0 ($p=0.2098$, $d=-0.19$) | 4.3% vs. 5.4% ($p=1.0000$) |

Controlling for host repository reveals why pooled baselines mislead:
1. **Ecosystem Self-Selection Explains Copilot's Review Intensity:** All 25 Copilot PRs occur in two strict enterprise repositories (`mlflow/mlflow`, `Azure/azure-sdk-for-python`) where same-repo humans already average 3.69 comments, 15.51h merge times, and 5.4% exact SZZ rework. Matching by repository collapses Copilot's review-comment effect size from $d = +0.24$ ($p = 0.0266$) to **$d = +0.01$ ($p = 0.9258$)**.
2. **Repo Velocity and Patch Size Confound Codex Speed:** Same-repo humans in Codex's ecosystems (`enrichmcp`, `julep`, `AutoGPT`) merge twice as fast as the global baseline (2.22h vs. 4.46h), and Codex patches are nearly **3× smaller** (median 16.5 vs. 47.0 added lines, $p = 0.0549$). Still, directional gaps persist across **6/9** shared repos for faster merges and fewer comments, lower test inclusion (35.3% vs. 50.7%), and higher exact SZZ rework (16.4% vs. 9.9%).
3. **Devin Mirrors Same-Repo Review While Testing More Frequently:** Inside `crewAI`, `marimo`, and `airbyte`, Devin matches human review comments (1.36 vs. 1.32, $p = 0.9025$), includes tests in **5/6** shared repos, and exhibits directionally lower line-level SZZ rework than same-repo humans (9.7% vs. 16.9%, $p = 0.2999$).

### 4.3 Methodological Audits: Clones and File-Level Rework Noise
- **Delta-Only Clone Subtraction:** In Phase 1 ($n = 125$), counting post-PR duplicates without subtracting pre-existing file clones produced a borderline Codex spike (0.26 vs. 0.03, $p = 0.0515$), caused by pre-existing duplicates in files like `AutoGPT#10095`. Enforcing strict delta subtraction at $n = 368$ reduced Codex's rate to **0.01** ($p = 0.7943$).
- **File-Level vs. Line-Level SZZ (~70% Noise):** Across 352 tracked PRs, naive 30-day file-level tracking flagged 42.8% of Human PRs and 37.8% of Agent PRs; strict line-modified SZZ dropped both to **11.7%** and **12.2%** ($p = 1.0000$), showing that roughly two-thirds of file-level bug-fix commits are unrelated churn in active modules.

## 5. Qualitative Code Audit: What Actually Broke
Inspecting confirmed strict-SZZ bug-fix diffs across agents identifies four concrete failure archetypes—plus an SZZ false-positive class requiring manual verification:

1. **Over-Defensive Control-Flow Short-Circuiting (`stanfordnlp/dspy#8318`, OpenAI Codex · 0.17h, 0 tests):** Codex added an `inspect.isclass()` guard inside `try / except TypeError: return []`. In Python 3.10, nested generic annotations (`list[dict[str, Event]]`) raise `TypeError` on `issubclass()`, causing Codex's early `return []` to silently abort recursive type extraction until replaced with `pass` in `#8320` (`4f154a7cac`).
2. **Missing Domain Edge Cases Despite Unit Tests (`marimo-team/marimo#3467`, Devin · 6.77h, tests=1):** Despite passing unit tests, Devin's dataframe sampling (`self.data[column].head(SAMPLE_SIZE).to_list()`) failed on timezone-aware `Datetime` columns, fixed in `#3584` (`34f46bc37e`) via `.dt.replace_time_zone(None)` and a Polars `BaseException` guard.
3. **Packaging Contract Violations Escaping Heavy Review (`Azure/azure-sdk-for-python#41852`, Copilot · 316h, 18 comments, tests=1):** Even after 13 days of review and 18 comments, Copilot exported lazy-loaded converter classes into `__all__`, violating SDK lazy-import rules until removed in `#42313` (`6e86b7a282`).
4. **Untested Configuration & Endpoint Omissions (`featureform/enrichmcp#91`, OpenAI Codex · 0.08h, 0 comments, 0 tests):** Merged in 5 minutes without review, Codex omitted `/mcp` from `http://localhost:8000` in an HTTP example client, patched immediately in `#92` (`19b1e8dd29`).
5. **SZZ Keyword False Positives (`stanfordnlp/dspy#8319`, OpenAI Codex):** Keyword matching flagged follow-up commit `b30c55cfbb` (`"fix style (#8337)"`), which was purely cosmetic formatting—highlighting the necessity of style/lint filtering and manual auditing.

## 6. Threats to Validity & Future Work
1. **Statistical Power Within Shared Repositories (Conclusion Validity):** Stratifying by repository reduces per-agent control pools (e.g., $n = 25$ vs. $39$ across two repos for Copilot), leaving borderline signals such as Copilot and Codex test rates ($p = 0.072$ and $p = 0.091$) underpowered. Scaling across 1,000+ PRs with mixed-effects regression (controlling jointly for repository random effects, patch size, and task type) is the natural next step.
2. **Lightweight SZZ vs. Full Local `git blame` (Construct Validity):** API-based diff matching avoids cloning multi-gigabyte repositories but can miss defects relocated during refactoring and can capture non-functional `"fix style"` commits without manual filtering.
3. **Test Effectiveness vs. Test Presence (Construct Validity):** As `marimo#3467` and `azure-sdk-for-python#41852` show, test inclusion does not guarantee fault detection. Future work will run containerized mutation testing to compare mutation kill scores across agent- and human-authored test suites.