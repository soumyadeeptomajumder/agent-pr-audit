```markdown
# Not All Coding Agents Are Equal: An Empirical Audit of Review Scrutiny, Code Maintainability, and 30-Day Rework in Python Pull Requests

## 1. Abstract
Autonomous AI coding agents increasingly submit pull requests directly to open-source repositories, yet most early evaluations treat "AI-generated PRs" as a single homogeneous group. Using 125 repository-matched, code-changing Python pull requests (66 AI-agent, 59 human) sampled from the AIDev (v3) benchmark, we evaluate static maintainability, test inclusion, code duplication, review scrutiny, and 30-day post-merge bug-fix churn. While pooled comparisons show negligible differences between AI agents and humans ($p > 0.18$), disaggregating by tool exposes stark behavioral divergence. Notably, OpenAI Codex PRs are merged significantly faster than human PRs (median 0.24 vs. 5.68 hours, $p = 0.0001$, large effect) with significantly fewer inline review comments (0.26 vs. 1.86, $p = 0.0107$, medium effect). Meanwhile, Devin submits tests more frequently than humans (64.5% vs. 52.5%) yet exhibits a steeper average Maintainability Index decline (-1.39 vs. -0.49) and a 48.4% 30-day file-level bug-fix incidence. These findings motivate agent-specific review policies and deeper line-level fault auditing.

## 2. Research Questions
- **RQ1 (Static Quality & Testing):** Do merged AI-agent Python PRs differ from repository-matched human PRs in patch size, cyclomatic complexity, Maintainability Index, Type-2 code clones, and test inclusion?
- **RQ2 (Review Scrutiny):** Do maintainers review PRs from different AI coding agents with the same rigor and merge latency as human PRs?
- **RQ3 (Post-Merge Stability):** Do files modified by AI-agent PRs experience higher bug-fix commit incidence within 30 days of merge?

## 3. Methodology
1. **Dataset Construction:** Starting from `hao-li/AIDev@v3` (2,807 repositories; 33,596 agent PRs; 6,618 human PRs), we isolated 98 Python repositories containing both merged AI-agent PRs ($n = 918$) and merged human PRs ($n = 1,007$). To prevent task-type confounding (e.g., documentation vs. feature builds), we restricted sampling to `fix`, `feat`, and `refactor` tasks and paired equal counts of agent and human PRs per repository, yielding 125 PRs touching Python source files (66 Agent: 31 Devin, 19 OpenAI Codex, 8 Copilot, 5 Cursor, 3 Claude Code; 59 Human).
2. **Static AST & Maintainability Extraction:** For each PR, we fetched pre-merge (`base`) and post-merge (`merge_commit`) Python snapshots via GitHub APIs, excluding test files from complexity calculations. We measured Cyclomatic Complexity and Maintainability Index deltas via `radon`, parsed test files via Python `ast` for assertion density, and normalized function ASTs (masking variable/function identifiers) to detect Type-2 clones.
3. **30-Day Survival Analysis:** For 121 PRs modifying production `.py` files (65 Agent, 56 Human), we queried non-merge commits touching the top three modified production files in the 30-day window following merge, flagging bug-fix and revert commits via regular-expression matching.
4. **Statistical Testing:** We applied two-sided Mann-Whitney U tests with Cliff's Delta ($d$) for continuous metrics and Fisher's Exact tests for binary rates ($\alpha = 0.05$).

## 4. Empirical Results

### Pooled vs. Disaggregated Findings
| Author Group | $n$ | Median Merge (hrs) | Mean Review Comments | Includes Tests (%) | Mean MI Delta | 30d Bug-Fix Incidence (%) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Human (Baseline)** | 59 (56*) | 5.68 | 1.86 | 52.5% | -0.49 | 35.7% |
| **All AI Agents (Pooled)** | 66 (65*) | — | 1.67 | 53.0% | -0.88 | 47.7% |
| **Devin** | 31 | 7.15 ($p=0.65$) | 1.16 ($p=0.60$) | 64.5% ($p=0.37$) | -1.39 ($p=0.25$) | 48.4% ($p=0.26$) |
| **OpenAI Codex** | 19 | **0.24 ($p=0.0001^*$)** | **0.26 ($p=0.0107^*$)** | 26.3% ($p=0.064$) | -0.46 ($p=0.34$) | 42.1% ($p=0.78$) |
| **Copilot** | 8 (7*) | 1.81 ($p=0.17$) | 4.75 ($p=0.70$) | 50.0% ($p=1.00$) | -0.32 ($p=0.78$) | 42.9% ($p=0.70$) |

*\*Sample sizes with tracked production `.py` files for 30-day rework analysis. Significance marked at $p < 0.05$.*

### Qualitative Case Studies
- **Rubber-Stamped Merge (`Significant-Gravitas/AutoGPT#10064`, Codex):** Merged in 0.3 minutes with zero inline comments and zero tests; its modified files required two bug-fix commits within 30 days.
- **Maintainability Erosion Despite Tests (`crewAIInc/crewAI#1899`, Devin):** Included unit tests but reduced Maintainability Index by 8.24 points, followed by two bug-fix commits within 30 days.

## 5. Threats to Validity & Planned Phase 2 Extensions
1. **File-Level vs. Line-Level Churn (Construct Validity):** Tracking 30-day commits at the file level can capture unrelated fixes in active modules. Phase 2 will use local `git blame` and SZZ-style line tracking to attribute bug-fixes strictly to agent-authored lines.
2. **Pre-Existing Clone Attribution (Internal Validity):** Inspection of `AutoGPT#10095` revealed that counting post-PR AST duplicates flagged clones already present in the file prior to the PR. Phase 2 will compute strict *delta clones* (`post_hashes - pre_hashes`) and cross-file repository clone detection.
3. **Per-Agent Statistical Power (Conclusion Validity):** Sample sizes for individual agents ($n = 19$ Codex, $n = 8$ Copilot, $n = 3$ Claude Code) limit power for borderline signals like Codex test rates ($p = 0.064$) and Type-2 clones ($p = 0.052$). Phase 2 will scale to 500+ Python PRs and add mutation testing on containerized test suites to evaluate whether agent-authored tests detect injected faults.