import os
import numpy as np
import pandas as pd
from scipy.stats import fisher_exact, mannwhitneyu


def cliffs_delta(x, y):
    x = np.asarray(x, dtype=float)
    y = np.asarray(y, dtype=float)
    if len(x) == 0 or len(y) == 0:
        return 0.0, "n/a"
    diff = x[:, None] - y[None, :]
    d = (np.sum(diff > 0) - np.sum(diff < 0)) / (len(x) * len(y))
    ad = abs(d)
    mag = (
        "negligible" if ad < 0.147 else
        "small" if ad < 0.33 else
        "medium" if ad < 0.474 else
        "large"
    )
    return float(d), mag


df = pd.read_csv("data/step7_szz_line_metrics.csv")
humans_all = df[df["group"] == "Human"].copy()

out = ["=== PHASE 3.5: WITHIN-REPOSITORY CONFOUNDING & PATCH-SIZE CHECK ===\n"]

for agent in ["OpenAI_Codex", "Devin", "Copilot"]:
    a_all = df[df["agent"] == agent].copy()
    shared_repos = sorted(set(a_all["repo_name"]).intersection(set(humans_all["repo_name"])))

    a_sub = a_all[a_all["repo_name"].isin(shared_repos)].copy()
    h_sub = humans_all[humans_all["repo_name"].isin(shared_repos)].copy()

    top_repos = a_sub["repo_name"].value_counts().head(3).to_dict()

    out.append(f"--- {agent} (n={len(a_sub)}) vs SAME-REPO Humans (n={len(h_sub)}) across {len(shared_repos)} shared repos ---")
    out.append(f"Top repos for {agent}: {top_repos}")

    # 1. Binary rate metrics (Fisher's Exact)
    for col, label in [
        ("has_tests", "PR Includes Tests (Rate)"),
        ("szz_exact_hit", "30d SZZ Exact Bug-Fix"),
    ]:
        a_col = a_sub[col].dropna()
        h_col = h_sub[col].dropna()
        a_yes, a_no = int(a_col.sum()), int((a_col == 0).sum())
        h_yes, h_no = int(h_col.sum()), int((h_col == 0).sum())
        _, p_val = fisher_exact([[a_yes, a_no], [h_yes, h_no]])
        star = " *" if p_val < 0.05 else ""
        out.append(
            f"  {label:<26} | {a_col.mean()*100:5.1f}% vs {h_col.mean()*100:5.1f}% | p={p_val:.4f}{star}"
        )

    # 2. Continuous metrics (Mann-Whitney U + Cliff's Delta)
    cont_metrics = [
        ("hours_to_merge", "Hours to Merge (Median)", "median"),
        ("review_comments", "Review Comments (Mean)", "mean"),
        ("prod_lines_added", "Prod Lines Added (Median)", "median"),
        ("avg_mi_delta", "Maintainability Delta", "mean"),
    ]
    for col, label, stat in cont_metrics:
        if col not in df.columns:
            continue
        a_vals = a_sub[col].dropna().values
        h_vals = h_sub[col].dropna().values
        if len(a_vals) == 0 or len(h_vals) == 0:
            continue
        _, p_val = mannwhitneyu(a_vals, h_vals, alternative="two-sided")
        d, mag = cliffs_delta(a_vals, h_vals)
        a_stat = np.median(a_vals) if stat == "median" else np.mean(a_vals)
        h_stat = np.median(h_vals) if stat == "median" else np.mean(h_vals)
        star = " *" if p_val < 0.05 else ""
        out.append(
            f"  {label:<26} | {a_stat:6.2f} vs {h_stat:6.2f} | p={p_val:.4f}{star} | d={d:+.2f} ({mag})"
        )

    # 3. Repo-level directional consistency (how many shared repos show the same direction?)
    repo_rows = []
    for r in shared_repos:
        ar = a_sub[a_sub["repo_name"] == r]
        hr = h_sub[h_sub["repo_name"] == r]
        if len(ar) >= 2 and len(hr) >= 2:
            repo_rows.append({
                "repo": r,
                "n_a": len(ar),
                "n_h": len(hr),
                "faster": ar["hours_to_merge"].median() < hr["hours_to_merge"].median(),
                "fewer_comments": ar["review_comments"].mean() < hr["review_comments"].mean(),
                "fewer_tests": ar["has_tests"].mean() < hr["has_tests"].mean(),
            })
    if repo_rows:
        rdf = pd.DataFrame(repo_rows)
        k = len(rdf)
        out.append(
            f"  Repo-level consistency (repos with >=2 PRs each, k={k}): "
            f"faster={int(rdf['faster'].sum())}/{k}, "
            f"fewer_comments={int(rdf['fewer_comments'].sum())}/{k}, "
            f"fewer_tests={int(rdf['fewer_tests'].sum())}/{k}"
        )
    out.append("")

report = "\n".join(out)
print(report)

os.makedirs("results", exist_ok=True)
with open("results/step9_within_repo_summary.txt", "w", encoding="utf-8") as f:
    f.write(report)
print("Saved to results/step9_within_repo_summary.txt")