import os
import re
import time
from datetime import timedelta

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
import requests
from scipy.stats import fisher_exact, mannwhitneyu

TOKEN = os.environ.get("GITHUB_TOKEN")
if not TOKEN:
    raise SystemExit(
        'GITHUB_TOKEN is not set in this terminal.\n'
        'Run this first in PowerShell:\n'
        '  $env:GITHUB_TOKEN = "your_github_token_here"\n'
        'Then run: python step5_survival_and_agents.py'
    )

HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
    "User-Agent": "agent-pr-audit-research",
}

BUGFIX_RE = re.compile(
    r"\b(fix|fixes|fixed|fixing|bug|revert|reverts|reverted|hotfix|broken|patch|regression)\b",
    re.IGNORECASE,
)


def is_test_file(filepath: str) -> bool:
    parts = filepath.lower().split("/")
    name = parts[-1]
    return (
        "test" in parts[:-1]
        or "tests" in parts[:-1]
        or name.startswith("test_")
        or name.endswith("_test.py")
    )


# --- 1. LOAD METRICS + MERGE TIMESTAMPS FROM STEP 2 ---
df = pd.read_csv("data/step3_code_metrics.csv")
agent_meta = pd.read_csv("data/python_agent_prs_enriched.csv")[
    ["repo_name", "number", "merged_at", "hours_to_merge"]
]
human_meta = pd.read_csv("data/python_human_prs_enriched.csv")[
    ["repo_name", "number", "merged_at", "hours_to_merge"]
]
meta = pd.concat([agent_meta, human_meta], ignore_index=True).drop_duplicates(
    subset=["repo_name", "number"]
)

df = df.merge(
    meta, left_on=["repo_name", "pr_number"], right_on=["repo_name", "number"], how="left"
).drop(columns=["number"])


# --- 2. PER-AGENT STATISTICAL TESTS (DEVIN & CODEX vs HUMAN) ---
print("=== PART A: PER-AGENT STATISTICAL TESTS vs HUMAN ===")
human_df = df[df["group"] == "Human"]

for target_agent in ["Devin", "OpenAI_Codex"]:
    sub = df[df["agent"] == target_agent]
    print(f"\n--- {target_agent} (n={len(sub)}) vs Human (n={len(human_df)}) ---")

    # Binary test inclusion rate via Fisher's exact test
    a_yes, a_no = int(sub["has_tests"].sum()), int((sub["has_tests"] == 0).sum())
    h_yes, h_no = int(human_df["has_tests"].sum()), int((human_df["has_tests"] == 0).sum())
    _, p_test = fisher_exact([[a_yes, a_no], [h_yes, h_no]])
    sig = "*" if p_test < 0.05 else " "
    print(f"{'PR Includes Tests (Rate)':<26} | {sub['has_tests'].mean():6.2f} vs {human_df['has_tests'].mean():6.2f} | p={p_test:.4f}{sig}")

    for col, label, agg in [
        ("hours_to_merge", "Hours to Merge (Median)", "median"),
        ("review_comments", "Review Comments (Mean)", "mean"),
        ("avg_mi_delta", "Maintainability Delta", "mean"),
        ("duplicate_funcs_in_pr", "Type-2 Clones (Mean)", "mean"),
    ]:
        av = sub[col].dropna()
        hv = human_df[col].dropna()
        _, p_val = mannwhitneyu(av, hv, alternative="two-sided")
        sig = "*" if p_val < 0.05 else " "
        print(f"{label:<26} | {getattr(av, agg)():6.2f} vs {getattr(hv, agg)():6.2f} | p={p_val:.4f}{sig}")


# --- 3. 30-DAY POST-MERGE REWORK & BUG-FIX CHURN ---
print(f"\n=== PART B: TRACKING 30-DAY POST-MERGE BUG-FIX CHURN ({len(df)} PRs) ===")
tracked_files_col = []
followup_col = []
bugfix_col = []
had_bugfix_col = []

for idx, row in df.iterrows():
    repo = row["repo_name"]
    pr_num = int(row["pr_number"])
    merged_dt = pd.to_datetime(row["merged_at"], format="ISO8601", utc=True, errors="coerce")

    if pd.isna(merged_dt):
        tracked_files_col.append(0)
        followup_col.append(None)
        bugfix_col.append(None)
        had_bugfix_col.append(None)
        continue

    # Start 2 minutes after merge so we never count the PR's own commit
    since_str = (merged_dt + timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    until_str = (merged_dt + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")

    r_files = requests.get(
        f"https://api.github.com/repos/{repo}/pulls/{pr_num}/files?per_page=100",
        headers=HEADERS,
        timeout=15,
    )
    if r_files.status_code != 200:
        tracked_files_col.append(0)
        followup_col.append(None)
        bugfix_col.append(None)
        had_bugfix_col.append(None)
        continue

    # Track up to the top 3 most-modified production .py files
    prod_files = [
        f for f in r_files.json()
        if f.get("filename", "").endswith(".py")
        and not is_test_file(f["filename"])
        and f.get("status") != "removed"
    ]
    prod_files.sort(key=lambda x: x.get("additions", 0), reverse=True)
    top_files = [f["filename"] for f in prod_files[:3]]

    unique_commits = {}
    for fname in top_files:
        r_c = requests.get(
            f"https://api.github.com/repos/{repo}/commits",
            headers=HEADERS,
            params={"path": fname, "since": since_str, "until": until_str, "per_page": 30},
            timeout=15,
        )
        if r_c.status_code != 200:
            continue
        for c in r_c.json():
            sha = c.get("sha")
            msg = (c.get("commit", {}).get("message") or "").splitlines()[0]
            if sha and not msg.startswith("Merge "):
                unique_commits[sha] = msg

    bugfixes = sum(1 for msg in unique_commits.values() if BUGFIX_RE.search(msg))
    n_follow = len(unique_commits)

    tracked_files_col.append(len(top_files))
    followup_col.append(n_follow if top_files else None)
    bugfix_col.append(bugfixes if top_files else None)
    had_bugfix_col.append(int(bugfixes > 0) if top_files else None)

    if (idx + 1) % 15 == 0 or (idx + 1) == len(df):
        print(f"  Processed {idx + 1}/{len(df)} PRs...")
    time.sleep(0.05)

df["prod_files_tracked"] = tracked_files_col
df["followup_commits_30d"] = followup_col
df["bugfix_commits_30d"] = bugfix_col
df["had_bugfix_30d"] = had_bugfix_col

os.makedirs("data", exist_ok=True)
os.makedirs("results", exist_ok=True)
df.to_csv("data/step5_survival_metrics.csv", index=False)

valid = df.dropna(subset=["had_bugfix_30d"]).copy()
print(f"\nSaved full survival dataset to data/step5_survival_metrics.csv (tracked {len(valid)} PRs with prod .py files)")

# --- 4. PRINT SURVIVAL RESULTS ---
print("\n=== 30-DAY POST-MERGE REWORK: AGENT vs HUMAN ===")
a_val = valid[valid["group"] == "Agent"]
h_val = valid[valid["group"] == "Human"]
for col, label in [
    ("followup_commits_30d", "Mean Follow-up Commits (30d)"),
    ("bugfix_commits_30d", "Mean Bug-Fix Commits (30d)"),
    ("had_bugfix_30d", "PR Needed Bug-Fix within 30d (%)"),
]:
    _, p_val = mannwhitneyu(a_val[col], h_val[col], alternative="two-sided")
    mult = 100 if "%" in label else 1
    print(f"{label:<34} | Agent: {a_val[col].mean()*mult:6.2f} | Human: {h_val[col].mean()*mult:6.2f} | p={p_val:.4f}")

print("\n=== 30-DAY POST-MERGE REWORK BY AUTHOR ===")
surv_summary = valid.groupby("agent").agg(
    n_prs=("pr_number", "count"),
    median_merge_hrs=("hours_to_merge", "median"),
    mean_comments=("review_comments", "mean"),
    mean_followup_30d=("followup_commits_30d", "mean"),
    mean_bugfix_30d=("bugfix_commits_30d", "mean"),
    pct_had_bugfix_30d=("had_bugfix_30d", lambda s: s.mean() * 100),
).sort_values("n_prs", ascending=False)
print(surv_summary.round(2))

# --- 5. GENERATE FIGURE 2: INTER-AGENT DIVERGENCE ---
plot_df = surv_summary[surv_summary["n_prs"] >= 5].copy()
order = [a for a in ["Human", "Devin", "OpenAI_Codex", "Copilot", "Cursor"] if a in plot_df.index]
plot_df = plot_df.loc[order]
colors = ["#DD8452" if a == "Human" else "#4C72B0" for a in plot_df.index]
labels = [f"{a}\n(n={int(plot_df.loc[a, 'n_prs'])})" for a in plot_df.index]

fig, axes = plt.subplots(1, 3, figsize=(15, 5))
fig.suptitle("Inter-Agent Divergence: Review Scrutiny, Test Rate & 30-Day Post-Merge Bug-Fixes", fontsize=13, fontweight="bold")

# Panel A: Inline Review Comments
axes[0].bar(labels, plot_df["mean_comments"], color=colors)
axes[0].set_title("A. Mean Inline Review Comments")
axes[0].set_ylabel("Comments per PR")
axes[0].grid(axis="y", linestyle="--", alpha=0.4)

# Panel B: Test Inclusion Rate (from full valid set)
test_rates = [valid[valid["agent"] == a]["has_tests"].mean() * 100 for a in plot_df.index]
axes[1].bar(labels, test_rates, color=colors)
axes[1].set_title("B. PRs Including Unit Tests (%)")
axes[1].set_ylabel("Percentage (%)")
axes[1].set_ylim(0, 100)
axes[1].grid(axis="y", linestyle="--", alpha=0.4)

# Panel C: 30-Day Post-Merge Bug-Fix Rate
axes[2].bar(labels, plot_df["pct_had_bugfix_30d"], color=colors)
axes[2].set_title("C. Files Needed Bug-Fix Within 30 Days (%)")
axes[2].set_ylabel("Percentage of PRs (%)")
axes[2].set_ylim(0, 100)
axes[2].grid(axis="y", linestyle="--", alpha=0.4)

plt.tight_layout(rect=[0, 0, 1, 0.94])
fig_path = "results/fig2_agent_divergence.png"
plt.savefig(fig_path, dpi=200)
print(f"\nSaved Figure 2 to {fig_path}")