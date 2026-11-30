import os
import matplotlib
matplotlib.use("Agg")  # Saves PNG directly without popping up a blocking window
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from scipy.stats import mannwhitneyu

os.makedirs("results", exist_ok=True)
df = pd.read_csv("data/step3_code_metrics.csv")

print(f"Loaded {len(df)} valid Python PRs "
      f"({(df['group'] == 'Agent').sum()} Agent, {(df['group'] == 'Human').sum()} Human)\n")


def cliffs_delta(x, y):
    """Non-parametric effect size used in empirical software engineering papers."""
    x_arr = np.asarray(x, dtype=float)
    y_arr = np.asarray(y, dtype=float)
    if len(x_arr) == 0 or len(y_arr) == 0:
        return 0.0, "N/A"
    diff = x_arr[:, None] - y_arr[None, :]
    d = (np.sum(diff > 0) - np.sum(diff < 0)) / (len(x_arr) * len(y_arr))
    ad = abs(d)
    if ad < 0.147:
        mag = "negligible"
    elif ad < 0.33:
        mag = "small"
    elif ad < 0.474:
        mag = "medium"
    else:
        mag = "large"
    return d, mag


# --- 1. PAPER-READY STATISTICAL TABLE ---
metrics = [
    ("prod_lines_added", "Prod Lines Added", "median"),
    ("has_tests", "PR Includes Tests (Rate)", "mean"),
    ("test_code_ratio", "Test-to-Code Ratio", "mean"),
    ("avg_cc_delta", "Complexity Delta", "mean"),
    ("avg_mi_delta", "Maintainability Delta", "mean"),
    ("duplicate_funcs_in_pr", "Type-2 Clones in PR", "mean"),
    ("assertions_per_test", "Assertions per Test", "median"),
    ("review_comments", "Inline Review Comments", "mean"),
]

a_df = df[df["group"] == "Agent"]
h_df = df[df["group"] == "Human"]

print("=== FULL STUDY: AGENT vs HUMAN (Mann-Whitney U + Cliff's Delta) ===")
print(f"{'Metric':<26} | {'Agent':>7} | {'Human':>7} | {'p-value':>8} | {'Cliff d (Size)'}")
print("-" * 78)

for col, label, agg in metrics:
    av = a_df[col].dropna()
    hv = h_df[col].dropna()
    if len(av) < 2 or len(hv) < 2:
        continue
    a_stat = getattr(av, agg)()
    h_stat = getattr(hv, agg)()
    _, p_val = mannwhitneyu(av, hv, alternative="two-sided")
    d, mag = cliffs_delta(av, hv)
    sig = "*" if p_val < 0.05 else " "
    print(f"{label:<26} | {a_stat:7.2f} | {h_stat:7.2f} | {p_val:7.4f}{sig} | {d:+.2f} ({mag})")

# --- 2. BREAKDOWN BY INDIVIDUAL AI CODING AGENT ---
print("\n=== BREAKDOWN BY AUTHOR / AI CODING AGENT ===")
agent_summary = df.groupby("agent").agg(
    n_prs=("pr_number", "count"),
    median_prod_lines=("prod_lines_added", "median"),
    test_rate=("has_tests", "mean"),
    mean_mi_delta=("avg_mi_delta", "mean"),
    mean_clones=("duplicate_funcs_in_pr", "mean"),
    mean_comments=("review_comments", "mean"),
).sort_values("n_prs", ascending=False)
print(agent_summary.round(2))

# --- 3. GENERATE 2x2 PUBLICATION FIGURE ---
fig, axes = plt.subplots(2, 2, figsize=(12, 9))
fig.suptitle("AI-Agent vs. Human Merged Python Pull Requests", fontsize=14, fontweight="bold")

# Panel A: Test Inclusion Rate by Coding Agent vs Human
ax = axes[0, 0]
plot_agents = agent_summary[agent_summary["n_prs"] >= 3].sort_values("test_rate", ascending=True)
colors = ["#4C72B0" if name != "Human" else "#DD8452" for name in plot_agents.index]
bars = ax.barh(
    [f"{name} (n={int(row['n_prs'])})" for name, row in plot_agents.iterrows()],
    plot_agents["test_rate"] * 100,
    color=colors,
)
ax.set_xlabel("PRs Including Unit Tests (%)")
ax.set_title("A. Test Inclusion Rate by Author")
ax.set_xlim(0, 105)
for bar in bars:
    w = bar.get_width()
    ax.text(w + 1.5, bar.get_y() + bar.get_height() / 2, f"{w:.0f}%", va="center", fontsize=9)

# Panel B: Production Lines Added (Log Scale)
ax = axes[0, 1]
ax.boxplot([a_df["prod_lines_added"] + 1, h_df["prod_lines_added"] + 1], showfliers=False)
ax.set_yscale("log")
ax.set_xticks([1, 2])
ax.set_xticklabels([f"AI Agent\n(n={len(a_df)})", f"Human\n(n={len(h_df)})"])
ax.set_ylabel("Production Lines Added (+1, log scale)")
ax.set_title("B. Patch Size Distribution")
ax.grid(axis="y", linestyle="--", alpha=0.4)

# Panel C: Maintainability Index Delta
ax = axes[1, 0]
a_mi = a_df["avg_mi_delta"].dropna()
h_mi = h_df["avg_mi_delta"].dropna()
ax.boxplot([a_mi, h_mi], showfliers=False)
ax.axhline(0, color="gray", linestyle="--", linewidth=1)
ax.set_xticks([1, 2])
ax.set_xticklabels(["AI Agent", "Human"])
ax.set_ylabel("Maintainability Index Delta (Higher = Better)")
ax.set_title("C. Code Maintainability Change")
ax.grid(axis="y", linestyle="--", alpha=0.4)

# Panel D: Inline Code Review Comments
ax = axes[1, 1]
ax.boxplot([a_df["review_comments"], h_df["review_comments"]], showfliers=False)
ax.set_xticks([1, 2])
ax.set_xticklabels(["AI Agent", "Human"])
ax.set_ylabel("Inline Review Comments per PR")
ax.set_title("D. Code Review Scrutiny")
ax.grid(axis="y", linestyle="--", alpha=0.4)

plt.tight_layout(rect=[0, 0, 1, 0.96])
out_path = "results/fig1_agent_vs_human.png"
plt.savefig(out_path, dpi=200)
print(f"\nSaved publication-style chart to {out_path}")