import os
import re
import pandas as pd
import requests
from scipy.stats import fisher_exact

TOKEN = os.environ.get("GITHUB_TOKEN")
HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "agent-pr-audit-qualitative",
}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"

df = pd.read_csv("data/step7_szz_line_metrics.csv")
valid = df.dropna(subset=["had_bugfix_30d"]).copy()

# --- 1. RE-PRINT PHASE 3 SUMMARY TABLE ---
print("=== PHASE 3: FILE-LEVEL vs. LINE-LEVEL SZZ 30-DAY BUG-FIX RATES ===")
print(f"{'Author Group':<15} | {'n':>3} | {'File-Level':>10} | {'SZZ Hunk':>10} | {'SZZ Exact':>10} | {'p (Exact vs Human)'}")
print("-" * 80)

h_valid = valid[valid["group"] == "Human"]
h_ex_yes, h_ex_no = int(h_valid["szz_exact_hit"].sum()), int((h_valid["szz_exact_hit"] == 0).sum())

for label, sub in [
    ("Human", h_valid),
    ("All Agents", valid[valid["group"] == "Agent"]),
    ("OpenAI_Codex", valid[valid["agent"] == "OpenAI_Codex"]),
    ("Devin", valid[valid["agent"] == "Devin"]),
    ("Copilot", valid[valid["agent"] == "Copilot"]),
    ("Cursor", valid[valid["agent"] == "Cursor"]),
    ("Claude_Code", valid[valid["agent"] == "Claude_Code"]),
]:
    n = len(sub)
    f_rate = sub["had_bugfix_30d"].mean() * 100
    hk_rate = sub["szz_hunk_hit"].mean() * 100
    ex_rate = sub["szz_exact_hit"].mean() * 100

    if label == "Human" or n < 10:
        p_str = "baseline" if label == "Human" else "n<10"
    else:
        a_yes, a_no = int(sub["szz_exact_hit"].sum()), int((sub["szz_exact_hit"] == 0).sum())
        _, p_val = fisher_exact([[a_yes, a_no], [h_ex_yes, h_ex_no]])
        p_str = f"p={p_val:.4f}" + (" *" if p_val < 0.05 else "")

    print(f"{label:<15} | {n:3d} | {f_rate:9.1f}% | {hk_rate:9.1f}% | {ex_rate:9.1f}% | {p_str}")

# --- 2. LIST ALL STRICT SZZ AGENT HITS & FLAG STYLE/LINT NOISE ---
STYLE_RE = re.compile(r"\b(style|lint|format|ruff|black|flake8|typo|docstring)\b", re.IGNORECASE)
agent_hits = valid[(valid["group"] == "Agent") & (valid["szz_exact_hit"] == 1)].copy()
agent_hits["likely_style_noise"] = agent_hits["szz_bugfix_msgs"].fillna("").apply(
    lambda m: bool(STYLE_RE.search(m))
)

print(f"\n=== ALL {len(agent_hits)} STRICT SZZ AI-AGENT HITS ===")
print("Counts by agent:", agent_hits["agent"].value_counts().to_dict())
print(f"Flagged as likely style/lint false positives: {int(agent_hits['likely_style_noise'].sum())}\n")

for _, r in agent_hits.sort_values(["likely_style_noise", "hours_to_merge"]).iterrows():
    tag = "[STYLE NOISE?]" if r["likely_style_noise"] else "[REAL BUG]    "
    msg = str(r["szz_bugfix_msgs"]).split(" | ")[0][:65]
    print(f"{tag} {r['agent']:<12} | {r['repo_name']}#{int(r['pr_number']):<5} | merge={r['hours_to_merge']:5.2f}h | tests={int(r['has_tests'])} | {msg}")

# --- 3. PULL EXACT FIX DIFFS FOR TOP 4 DIVERSE REAL BUGS ---
real_bugs = agent_hits[~agent_hits["likely_style_noise"]].sort_values("hours_to_merge")

# Pick our strongest qualitative showcase: dspy#8318, keep#5101, enrichmcp#91, plus 1 Devin/Copilot hit if available
chosen = []
for target in [("stanfordnlp/dspy", 8318), ("keephq/keep", 5101), ("featureform/enrichmcp", 91)]:
    match = real_bugs[(real_bugs["repo_name"] == target[0]) & (real_bugs["pr_number"] == target[1])]
    if not match.empty:
        chosen.append(match.iloc[0])

for ag in ["Devin", "Copilot", "Claude_Code"]:
    ag_match = real_bugs[real_bugs["agent"] == ag]
    if not ag_match.empty:
        chosen.append(ag_match.iloc[0])

out_lines = ["=== OPTION 2: QUALITATIVE BUG-FIX DIFF AUDIT ===\n"]
print("\n=== FETCHING EXACT BUG-FIX DIFFS FOR QUALITATIVE AUDIT ===")

for r in chosen[:5]:
    repo = r["repo_name"]
    pr_num = int(r["pr_number"])
    first_url = str(r["szz_bugfix_urls"]).split(" | ")[0].strip()
    sha = first_url.rstrip("/").split("/")[-1]
    msg = str(r["szz_bugfix_msgs"]).split(" | ")[0]
    matched_line = str(r["szz_matched_line"])

    header = (
        f"\n--- [{r['agent']}] {repo}#{pr_num} -> Fix Commit {sha} ---\n"
        f"PR: https://github.com/{repo}/pull/{pr_num} (merged in {r['hours_to_merge']:.2f}h, comments={int(r['review_comments'])}, tests={int(r['has_tests'])})\n"
        f"Fix Commit: {first_url} | \"{msg}\"\n"
        f"Broken PR Line: {matched_line}\n"
    )
    out_lines.append(header)
    print(header.strip())

    resp = requests.get(f"https://api.github.com/repos/{repo}/commits/{sha}", headers=HEADERS, timeout=20)
    if resp.status_code != 200:
        out_lines.append("  (Could not fetch commit diff)\n")
        continue

    for cf in resp.json().get("files", []):
        patch = cf.get("patch", "")
        # Print only the hunk that actually touched our broken line (or first matching .py file)
        if cf.get("filename", "").endswith(".py") and (matched_line[:25] in patch or len(resp.json().get("files", [])) == 1):
            snippet = "\n".join(patch.splitlines()[:28])
            block = f"File: {cf['filename']}\n{snippet}\n"
            out_lines.append(block)
            print(block)
            break

with open("results/qualitative_audit_diffs.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out_lines))
print("Saved full qualitative diffs to results/qualitative_audit_diffs.txt")