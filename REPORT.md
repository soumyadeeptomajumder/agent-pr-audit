# Not All Coding Agents Are Equal: Review Polarization, Testing Discipline, and 30-Day Rework in Python Pull Requests

## 1. Abstract
Autonomous AI coding agents increasingly submit pull requests directly to production open-source repositories, yet empirical studies often evaluate "AI-generated PRs" as a single homogeneous category. Using **368 repository-matched, code-changing Python pull requests** (179 AI-agent, 189 human) sampled from the AIDev (v3) benchmark, we audit static maintainability, strict delta-only Type-2 code clones, test inclusion, code review scrutiny, and 30-day post-merge bug-fix churn. Disaggregating by coding agent uncovers sharp **review polarization**: OpenAI Codex PRs ($n = 68$) are merged significantly faster than human PRs (median 0.82 vs. 4.46 hours, $p = 0.0018$, Cliff's $d = -0.26$), receive significantly fewer inline review comments (0.87 vs. 1.88, $p = 0.0106$, $d = -0.18$), and include unit tests at significantly lower rates (35.3% vs. 54.0%, $p = 0.0107$). In stark contrast, GitHub Copilot PRs ($n = 25$) receive **3× more inline review comments** than human PRs (5.80 vs. 1.88, $p = 0.0266$, $d = +0.24$), while Devin ($n = 66$) includes tests more often than humans (68.2% vs. 54.0%, $p = 0.0595$). Crucially, after correcting a Phase 1 measurement artifact to enforce strict delta-only clone attribution, newly introduced clones are rare across all major groups ($p > 0.27$), and 30-day file-level bug-fix incidence does not exceed human baselines ($p > 0.24$). These results suggest that the primary risk of current AI-agent adoption lies in **inconsistent review governance** rather than uniform code degradation.

## 2. Research Questions
- **RQ1 (Static Quality & Testing):** Do merged Python PRs from individual AI coding agents differ from repository-matched human PRs in Maintainability Index change, newly introduced Type-2 code clones, and unit test inclusion?
- **RQ2 (Review Governance):** Do maintainers apply consistent merge latency and inline review scrutiny across different AI coding agents relative to human contributors?
- **RQ3 (Post-Merge Stability):** Do production Python files modified by AI-agent PRs require higher bug-fix commit incidence within 30 days of merge?

## 3. Methodology
1. **Task-Controlled Paired Dataset:** Starting from `hao-li/AIDev@v3` (2,807 repositories; 33,596 agent PRs; 6,618 human PRs), we isolated 98 shared Python repositories containing both merged AI-agent PRs ($n = 918$) and merged human PRs ($n = 1,007$). To prevent task-type confounding (e.g., comparing documentation edits against feature builds), we restricted sampling to `fix`, `feat`, and `refactor` PRs and paired equal numbers of agent and human PRs per repository, yielding **368 PRs modifying Python source files** (179 Agent: 68 OpenAI Codex, 66 Devin, 25 Copilot, 11 Cursor, 9 Claude Code; 189 Human).
2. **Static AST & Delta-Only Clone Extraction:** For each PR, we fetched pre-merge (`base`) and post-merge (`merge_commit`) Python snapshots via GitHub APIs, separating production files from test files. We measured Cyclomatic Complexity and Maintainability Index (MI) deltas via `radon`, and normalized non-trivial function ASTs ($\ge 4$ statements, masking variable and function identifiers) to detect Type-2 clones. To avoid attributing pre-existing repository duplicates to a PR, we computed strict delta-only clones:
   $$\text{New Clones} = \sum_{h} \max\Big(0,\; (\text{after}[h] - 1) - \max(0,\, \text{before}[h] - 1)\Big)$$
3. **30-Day Post-Merge Survival Tracking:** Across **352 PRs** modifying production `.py` files (172 Agent, 180 Human), we queried non-merge commits touching the top three modified production files during the 30 days after merge, flagging bug-fix and revert commits via regular-expression matching.
4. **Statistical Analysis:** We applied two-sided Mann-Whitney U tests with Cliff's Delta ($d$) for continuous distributions and two-sided Fisher's Exact tests for binary rates ($\alpha = 0.05$).

## 4. Empirical Results

### Per-Agent Performance vs. Repository-Matched Human Baseline
| Author Group | $n$ ($n_{\text{surv}}$) | Median Merge (hrs) | Mean Comments | Includes Tests (%) | Mean MI Delta | New Type-2 Clones | 30d Bug-Fix Rate (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Human (Baseline)** | 189 (180) | 4.46 | 1.88 | 54.0% | -0.58 | 0.03 | 42.8% |
| **OpenAI Codex** | 68 (67) | **0.82 ($p=0.0018^*$)** | **0.87 ($p=0.0106^*$)** | **35.3% ($p=0.0107^*$)** | -0.55 ($p=0.35$) | 0.01 ($p=0.79$) | 34.3% ($p=0.25$) |
| **Devin** | 66 (62) | 8.07 ($p=0.11$) | 1.36 ($p=0.84$) | 68.2% ($p=0.060$) | -1.01 ($p=0.72$) | 0.03 ($p=0.27$) | 41.9% ($p=1.00$) |
| **Copilot** | 25 (23) | 4.04 ($p=0.70$) | **5.80 ($p=0.0266^*$)** | 36.0% ($p=0.13$) | -0.38 ($p=0.35$) | 0.00 ($p=0.61$) | 30.4% ($p=0.37$) |
| **Cursor** | 11 (11) | 2.86 | 2.27 | 45.5% | -6.58 | 0.18 | 27.3% |
| **Claude Code** | 9 (9) | 3.94 | 2.11 | 55.6% | -0.00 | 0.00 | 66.7% |

*\*Statistically significant vs. Human at $\alpha = 0.05$. Effect sizes for significant continuous differences: Codex merge latency $d = -0.26$ (small), Codex comments $d = -0.18$ (small), Copilot comments $d = +0.24$ (small). Formal hypothesis tests omitted for Cursor ($n = 11$) and Claude Code ($n = 9$) due to small sample sizes.*

### Methodological Audit: How Delta-Only Attribution Changed Our Findings
In our Phase 1 pilot ($n = 125$), counting post-PR AST duplicates without subtracting pre-existing file clones produced a borderline clone elevation for OpenAI Codex (0.26 vs. 0.03, $p = 0.0515$). Manual inspection of flagged PRs (e.g., `AutoGPT#10095`, which added only 4 lines) revealed pre-existing duplicates in the target file. After implementing strict delta-only clone subtraction and scaling to $n = 368$, Codex's new-clone rate dropped to **0.01** ($p = 0.7943$), while true newly introduced clones concentrated in large patches such as `AgentOps-AI/agentops#1156` (Cursor, 949 added lines, 2 clones) and `crewAIInc/crewAI#1892` (Devin, 706 added lines, 1 clone).

### Qualitative Case Studies
- **Fast-Tracked Untested Merges:** `Significant-Gravitas/AutoGPT#10064` (0.3 min, 0 comments, 0 tests, 2 follow-up bug-fixes) and `567-labs/instructor#1677` (0.6 min, 0 comments, 0 tests, 1 follow-up bug-fix) illustrate how Codex PRs can bypass human review entirely.
- **Maintainability Erosion Despite Tests:** `crewAIInc/crewAI#1899` (Devin) included unit tests yet dropped Maintainability Index by **-8.24** points and saw 2 file-level bug-fix commits within 30 days.

## 5. Threats to Validity & Planned Phase 3 Extensions
1. **File-Level vs. Line-Level Fault Attribution (Construct Validity):** Tracking 30-day bug-fixes at the file level can capture unrelated fixes in active modules. Phase 3 will apply local `git blame` / SZZ line-level tracking to link bug-fix commits strictly to agent-authored lines.
2. **Test Quality vs. Test Presence (Construct Validity):** Measuring whether a PR includes unit tests does not verify whether those tests catch real faults. Phase 3 will run containerized mutation testing on paired agent/human PRs (especially Devin's 68.2% test-inclusion cohort) to compare mutation kill scores against line coverage.
3. **Repository Confounding Across Tools (External Validity):** Specific coding agents cluster in certain repositories (e.g., Devin in `crewAI`, Codex in `AutoGPT` and `enrichmcp`), meaning repository-specific CI and maintainer policies may partially drive the observed review polarization. Phase 3 will fit mixed-effects regression models controlling for repository fixed effects.