import os
import numpy as np
import pandas as pd
from scipy.stats import fisher_exact, mannwhitneyu

os.makedirs("results", exist_ok=True)
df = pd.read_csv("data/step5_survival_metrics.csv")
human_df = df[df["group"] == "Human"]


def cliffs_delta(x, y):
    x_arr = np.asarray(x, dtype=float)
    y_arr = np.asarray(y, dtype=float)
    if len(x_arr) == 0 or len(y_arr) == 0:
        return 0.0, "N/A"
    diff = x_arr[:, None] - y_arr[None, :]
    d = (np.sum(diff > 0) - np.sum(diff < 0)) / (len(x_arr) * len(y_arr))
    ad = abs(d)
    mag = "negligible" if ad < 0.147 else "small" if ad < 0.33 else "medium" if ad < 0.474 else "large"
    return d, mag


lines = []
def log(text=""):
    print(text)
    lines.append(text)


log("=== PER-AGENT STATISTICAL SIGNIFICANCE vs HUMAN ===")
for target_agent in ["Devin", "OpenAI_Codex", "Copilot"]:
    sub = df[df["agent"] == target_agent]
    log(f"\n--- {target_agent} (n={len(sub)}) vs Human (n={len(human_df)}) ---")

    # Binary metrics via Fisher's Exact Test
    for col, label in [
        ("has_tests", "PR Includes Tests (Rate)"),
        ("had_bugfix_30d", "Needed 30d Bug-Fix (Rate)"),
    ]:
        s_valid = sub[col].dropna()
        h_valid = human_df[col].dropna()
        _, p_val = fisher_exact([
            [int(s_valid.sum()), int((s_valid == 0).sum())],
            [int(h_valid.sum()), int((h_valid == 0).sum())],
        ])
        sig = " *" if p_val < 0.05 else ""
        log(f"{label:<28} | {s_valid.mean()*100:5.1f}% vs {h_valid.mean()*100:5.1f}% | p={p_val:.4f}{sig}")

    # Continuous metrics via Mann-Whitney U + Cliff's Delta
    for col, label, agg in [
        ("hours_to_merge", "Hours to Merge (Median)", "median"),
        ("review_comments", "Review Comments (Mean)", "mean"),
        ("avg_mi_delta", "Maintainability Delta", "mean"),
        ("duplicate_funcs_in_pr", "Type-2 Clones (Mean)", "mean"),
    ]:
        av = sub[col].dropna()
        hv = human_df[col].dropna()
        _, p_val = mannwhitneyu(av, hv, alternative="two-sided")
        d, mag = cliffs_delta(av, hv)
        sig = " *" if p_val < 0.05 else ""
        log(f"{label:<28} | {getattr(av, agg)():6.2f} vs {getattr(hv, agg)():6.2f} | p={p_val:.4f}{sig} | d={d:+.2f} ({mag})")


# --- EXTRACT CONCRETE QUALITATIVE CASE STUDIES ---
log("\n=== TOP QUALITATIVE CASE STUDIES TO INSPECT ON GITHUB ===")

# Case 1: Fastest-merged OpenAI_Codex PRs with 0 comments that later needed a 30d bug-fix
codex_cases = df[
    (df["agent"] == "OpenAI_Codex")
    & (df["review_comments"] == 0)
    & (df["had_bugfix_30d"] == 1)
].sort_values("hours_to_merge").head(3)

log("\n1. Rubber-Stamped OpenAI_Codex PRs (0 comments, later needed bug-fix):")
for _, r in codex_cases.iterrows():
    url = f"https://github.com/{r['repo_name']}/pull/{int(r['pr_number'])}"
    log(f"   - {url} | merged in {r['hours_to_merge']*60:.1f} min | tests={int(r['has_tests'])} | 30d_bugfixes={int(r['bugfix_commits_30d'])}")

# Case 2: Devin PRs with the sharpest Maintainability Index drop that needed a 30d bug-fix
devin_cases = df[
    (df["agent"] == "Devin")
    & (df["had_bugfix_30d"] == 1)
].sort_values("avg_mi_delta").head(3)

log("\n2. Devin PRs with Sharpest Maintainability Drops (later needed bug-fix):")
for _, r in devin_cases.iterrows():
    url = f"https://github.com/{r['repo_name']}/pull/{int(r['pr_number'])}"
    log(f"   - {url} | MI delta={r['avg_mi_delta']:.2f} | tests={int(r['has_tests'])} | 30d_bugfixes={int(r['bugfix_commits_30d'])}")

# Case 3: Agent PRs that introduced Type-2 AST clones
clone_cases = df[
    (df["group"] == "Agent") & (df["duplicate_funcs_in_pr"] > 0)
].sort_values("duplicate_funcs_in_pr", ascending=False).head(3)

log("\n3. AI-Agent PRs Introducing Type-2 Function Clones:")
for _, r in clone_cases.iterrows():
    url = f"https://github.com/{r['repo_name']}/pull/{int(r['pr_number'])}"
    log(f"   - {url} | agent={r['agent']} | clones={int(r['duplicate_funcs_in_pr'])} | prod_lines={int(r['prod_lines_added'])}")

with open("results/final_stats_summary.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("\nSaved complete stats & case study links to results/final_stats_summary.txt")