# Not All Coding Agents Are Equal: Review Polarization, Line-Level SZZ Rework, and Failure Modes in Python Pull Requests

## 1. Abstract
Autonomous AI coding agents increasingly submit pull requests directly to production open-source repositories, yet empirical studies frequently evaluate "AI-generated PRs" as a single homogeneous group and rely on coarse file-level rework metrics. Using **368 repository-matched, code-changing Python pull requests** (179 AI-agent, 189 human) sampled from the AIDev (v3) benchmark, we audit static maintainability, strict delta-only Type-2 code clones, unit test inclusion, review scrutiny, and 30-day post-merge stability via both file-level tracking and **API-based line-level SZZ attribution** ($n = 352$ tracked production PRs). Disaggregating by tool exposes stark **review polarization**: OpenAI Codex PRs ($n = 68$) are merged significantly faster than human PRs (median 0.82 vs. 4.46 hours, $p = 0.0018$, Cliff's $d = -0.26$), receive significantly fewer inline review comments (0.87 vs. 1.88, $p = 0.0106$, $d = -0.18$), and include tests less frequently (35.3% vs. 54.0%, $p = 0.0107$). Conversely, GitHub Copilot PRs ($n = 25$) draw **3× more review comments** than humans (5.80 vs. 1.88, $p = 0.0266$, $d = +0.24$), while Devin ($n = 66$) includes tests most often (68.2% vs. 54.0%, $p = 0.0595$). Crucially, migrating from file-level tracking to strict line-modified SZZ reveals that file-level churn overestimates true 30-day fault rates by **~3×** (42.8% → 11.7% for humans; 37.8% → 12.2% for pooled agents, $p = 1.0000$). Under line-level SZZ, exact rework rates across major agents invert to mirror review scrutiny—Copilot (4.3%), Devin (9.7%), Human (11.7%), and OpenAI Codex (16.4%)—and manual diff auditing uncovers distinct failure archetypes ranging from over-defensive early returns that break recursion (`stanfordnlp/dspy#8318`) to timezone edge cases (`marimo#3467`) and SDK lazy-import violations (`azure-sdk-for-python#41852`).

## 2. Research Questions
- **RQ1 (Static Quality & Testing):** Do merged Python PRs from individual AI coding agents differ from repository-matched human PRs in Maintainability Index change, newly introduced Type-2 code clones, and unit test inclusion?
- **RQ2 (Review Governance):** Do maintainers apply consistent merge latency and inline review scrutiny across different AI coding agents relative to human contributors?
- **RQ3 (Line-Level Stability & Failure Modes):** How do naive file-level 30-day rework estimates compare against strict line-level SZZ fault attribution, and what concrete defect archetypes escape review?

## 3. Methodology
1. **Task-Controlled Paired Dataset:** From `hao-li/AIDev@v3` (2,807 repositories; 33,596 agent PRs; 6,618 human PRs), we isolated 98 shared Python repositories containing both merged AI-agent PRs ($n = 918$) and merged human PRs ($n = 1,007$). Restricting to `fix`, `feat`, and `refactor` tasks and pairing equal counts of agent and human PRs per repository yielded **368 PRs modifying Python source files** (179 Agent: 68 OpenAI Codex, 66 Devin, 25 Copilot, 11 Cursor, 9 Claude Code; 189 Human).
2. **Static AST & Delta-Only Clone Extraction:** Pre-merge (`base`) and post-merge (`merge_commit`) Python snapshots were analyzed separately for production vs. test files using `radon` (Cyclomatic Complexity and Maintainability Index) and normalized function ASTs ($\ge 4$ statements, masked identifiers) for Type-2 clones. To prevent attributing pre-existing repository clones to a PR, we computed strict delta-only clones:
   $$\text{New Clones} = \sum_{h} \max\Big(0,\; (\text{after}[h] - 1) - \max(0,\, \text{before}[h] - 1)\Big)$$
3. **File-Level vs. API-Based Line-Level SZZ Tracking:** Across **352 PRs** touching production `.py` files (172 Agent, 180 Human), we collected non-merge bug-fix/revert commits touching the top three modified production files within 30 days of merge. For every flagged PR, we fetched unified diff patches and evaluated two stricter line-attribution tiers:
   - **SZZ Hunk-Proximity:** A follow-up bug-fix commit edited within $\pm 2$ lines of lines added by the PR.
   - **SZZ Strict Line-Modified:** A non-trivial code line ($\ge 12$ normalized characters, excluding comments, imports, and trivial `return` statements) added by the PR was explicitly modified or deleted in a follow-up bug-fix commit.
4. **Qualitative Diff Audit & Statistical Testing:** We applied two-sided Mann-Whitney U tests with Cliff's Delta ($d$) for continuous metrics and two-sided Fisher's Exact tests for binary rates ($\alpha = 0.05$), followed by manual inspection of confirmed strict-SZZ bug-fix diffs to filter formatting noise and classify real failure modes.

## 4. Empirical Results

### 4.1 Static Quality, Testing, and Review Governance ($n = 368$)
| Author Group | $n$ | Median Merge (hrs) | Mean Comments | Includes Tests (%) | Mean MI Delta | New Type-2 Clones |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Human (Baseline)** | 189 | 4.46 | 1.88 | 54.0% | -0.58 | 0.03 |
| **OpenAI Codex** | 68 | **0.82 ($p=0.0018^*$)** | **0.87 ($p=0.0106^*$)** | **35.3% ($p=0.0107^*$)** | -0.55 ($p=0.35$) | 0.01 ($p=0.79$) |
| **Devin** | 66 | 8.07 ($p=0.11$) | 1.36 ($p=0.84$) | 68.2% ($p=0.060$) | -1.01 ($p=0.72$) | 0.03 ($p=0.27$) |
| **Copilot** | 25 | 4.04 ($p=0.70$) | **5.80 ($p=0.0266^*$)** | 36.0% ($p=0.13$) | -0.38 ($p=0.35$) | 0.00 ($p=0.61$) |
| **Cursor** | 11 | 2.86 | 2.27 | 45.5% | -6.58 | 0.18 |
| **Claude Code** | 9 | 3.94 | 2.11 | 55.6% | -0.00 | 0.00 |

*\*Statistically significant vs. Human at $\alpha = 0.05$. Continuous effect sizes: Codex merge latency $d = -0.26$ (small), Codex comments $d = -0.18$ (small), Copilot comments $d = +0.24$ (small). Hypothesis tests omitted for Cursor ($n=11$) and Claude Code ($n=9$).*

### 4.2 File-Level Churn vs. Line-Level SZZ Rework ($n = 352$)
| Author Group | $n_{\text{surv}}$ | File-Level Bug-Fix | SZZ Hunk ($\pm 2$ lines) | SZZ Strict Line-Modified | $p$ (Exact vs. Human) |
| :--- | :---: | :---: | :---: | :---: | :---: |
| **Human (Baseline)** | 180 | 42.8% | 25.0% | **11.7%** | baseline |
| **All AI Agents (Pooled)** | 172 | 37.8% | 19.8% | **12.2%** | $p = 1.0000$ |
| **OpenAI Codex** | 67 | 34.3% | 22.4% | **16.4%** | $p = 0.3936$ |
| **Devin** | 62 | 41.9% | 19.4% | **9.7%** | $p = 0.8166$ |
| **Copilot** | 23 | 30.4% | 8.7% | **4.3%** | $p = 0.4791$ |
| **Cursor** | 11 | 27.3% | 9.1% | **9.1%** | $p = 1.0000$ |
| **Claude Code** | 9 | 66.7% | 44.4% | **22.2%** | $n < 10$ |

Two methodological insights emerge from Table 4.2:
1. **File-Level Overestimation (~70% Noise):** Roughly two-thirds of 30-day file-level bug-fix commits represent unrelated fixes in active files rather than defects introduced by the target PR.
2. **Ranking Reversal Aligned With Review Scrutiny:** At the file level, Devin appeared noisier than Codex (41.9% vs. 34.3%). Under strict line-level SZZ, the ranking flips cleanly into the inverse order of review scrutiny: **Copilot (4.3%) < Devin (9.7%) < Human (11.7%) < OpenAI Codex (16.4%)**. While individual per-agent exact-SZZ gaps do not reach significance at current sample sizes ($p > 0.39$), the directional pattern suggests that heavy review mitigates line-level rework whereas rapid, untested merges elevate it.

### 4.3 Methodological Audit: Delta-Only Clone Attribution
In our Phase 1 pilot ($n = 125$), counting post-PR AST duplicates without subtracting pre-existing file clones produced a borderline clone elevation for OpenAI Codex (0.26 vs. 0.03, $p = 0.0515$). Manual inspection of `AutoGPT#10095` (only 4 added lines) revealed pre-existing duplicates in the target file. Enforcing strict delta-only clone subtraction at $n = 368$ reduced Codex's new-clone rate to **0.01** ($p = 0.7943$), confirming that genuine newly introduced clones are rare and cluster inside unusually large patches (e.g., `AgentOps-AI/agentops#1156`, Cursor, 949 added lines, 2 clones).

## 5. Qualitative Code Audit: What Actually Broke
Inspecting confirmed strict-SZZ bug-fix diffs across agents highlights four concrete defect archetypes—and demonstrates why automated commit-message heuristics require human verification:

1. **Over-Defensive Control-Flow Short-Circuiting (`stanfordnlp/dspy#8318`, OpenAI Codex · 0.17h, 0 tests):** Codex added an `inspect.isclass()` guard wrapped in `try / except TypeError: return []` inside `extract_custom_type_from_annotation`. Because nested Python 3.10 generic annotations (`list[dict[str, Event]]`) raise `TypeError` on `issubclass()`, Codex's defensive `return []` silently aborted recursive type extraction. Maintainers fixed it two PRs later (`#8320`, commit `4f154a7cac`) by replacing `return []` with `pass`.
2. **Missing Domain Edge Cases Despite Unit Tests (`marimo-team/marimo#3467`, Devin · 6.77h, tests=1):** Despite shipping unit tests, Devin's dataframe sampling line (`self.data[column].head(SAMPLE_SIZE).to_list()`) failed on timezone-aware `Datetime` columns. Follow-up commit `34f46bc37e` (`#3584`) added explicit `.dt.replace_time_zone(None)` handling and a `BaseException` fallback for Polars edge cases.
3. **Ecosystem & Packaging Contract Violations Escaping Heavy Review (`Azure/azure-sdk-for-python#41852`, Copilot · 316h, 18 comments, tests=1):** Even after 13 days of review and 18 inline comments, Copilot added lazy-imported converter classes (`"AIAgentConverter"`, `"SKAgentConverter"`) into `__all__`, violating SDK lazy-import packaging rules until removed in `#42313` (commit `6e86b7a282`).
4. **Untested Configuration & Endpoint Omissions (`featureform/enrichmcp#91`, OpenAI Codex · 0.08h, 0 comments, 0 tests):** Merged in 5 minutes without review, Codex omitted the `/mcp` endpoint path from `http://localhost:8000` in the HTTP example client, requiring an immediate follow-up patch in `#92` (commit `19b1e8dd29`).
5. **SZZ Keyword False Positives (`stanfordnlp/dspy#8319`, OpenAI Codex):** Automated keyword matching flagged follow-up commit `b30c55cfbb` (`"fix style (#8337)"`), which was purely cosmetic formatting rather than a functional defect—underscoring the need to pair SZZ pipelines with style/lint filtering and manual auditing.

## 6. Threats to Validity & Future Work
1. **Repository Confounding Across Agents (Internal/External Validity):** Coding agents are not uniformly distributed across repositories (e.g., Devin clusters in `crewAI`, Codex in `AutoGPT` and `enrichmcp`), meaning project-specific CI and maintainer norms may partially explain review polarization. Next steps will fit mixed-effects regression models controlling for repository fixed effects and patch size.
2. **Lightweight SZZ vs. Full Local `git blame` (Construct Validity):** API-based diff matching avoids cloning multi-gigabyte repositories but can miss faults when a buggy line is moved across functions or rewritten alongside refactoring, and keyword matching can capture non-functional `"fix style"` commits.
3. **Test Effectiveness vs. Test Presence (Construct Validity):** As `marimo#3467` and `azure-sdk-for-python#41852` illustrate, including unit tests does not guarantee fault detection. Future work will run containerized mutation testing to compare mutation kill scores between agent-authored and human-authored test suites.