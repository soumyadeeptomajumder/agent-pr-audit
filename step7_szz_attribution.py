import os
import re
import time
from datetime import timedelta

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import requests
from scipy.stats import fisher_exact

TOKEN = os.environ.get("GITHUB_TOKEN")
if not TOKEN:
    raise SystemExit(
        'GITHUB_TOKEN is not set.\n'
        'Close and reopen your VS Code terminal (if you ran setx), or run:\n'
        '  $env:GITHUB_TOKEN = "your_token_here"\n'
        'Then run: python step7_szz_attribution.py'
    )

HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
    "User-Agent": "agent-pr-audit-szz-v3",
}

BUGFIX_RE = re.compile(
    r"\b(fix|fixes|fixed|fixing|bug|revert|reverts|reverted|hotfix|broken|patch|regression)\b",
    re.IGNORECASE,
)
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")


def is_test_file(filepath: str) -> bool:
    parts = filepath.lower().split("/")
    name = parts[-1]
    return (
        "test" in parts[:-1]
        or "tests" in parts[:-1]
        or name.startswith("test_")
        or name.endswith("_test.py")
    )


def normalize_code_line(raw: str) -> str:
    return re.sub(r"\s+", " ", raw.strip())


def is_meaningful_line(norm: str) -> bool:
    if len(norm) < 12:
        return False
    skip_prefixes = ("#", '"""', "'''", "import ", "from ", "pass", "else:", "try:", "finally:")
    if norm.startswith(skip_prefixes):
        return False
    if norm in {"return None", "return True", "return False", "return {}", "return []"}:
        return False
    return True


def parse_pr_added_lines(patch: str):
    """Extract (set of meaningful added code lines, set of added new-file line numbers)."""
    added_code = set()
    added_nums = set()
    if not patch:
        return added_code, added_nums

    new_ln = 0
    for line in patch.splitlines():
        m = HUNK_RE.match(line)
        if m:
            new_ln = int(m.group(3))
            continue
        if line.startswith("+") and not line.startswith("+++"):
            added_nums.add(new_ln)
            norm = normalize_code_line(line[1:])
            if is_meaningful_line(norm):
                added_code.add(norm)
            new_ln += 1
        elif line.startswith("-") and not line.startswith("---"):
            continue
        elif line.startswith(" "):
            new_ln += 1
    return added_code, added_nums


def parse_bugfix_touched_lines(patch: str):
    """Extract (set of deleted/modified code lines, set of touched old-file line numbers)."""
    deleted_code = set()
    touched_old_nums = set()
    if not patch:
        return deleted_code, touched_old_nums

    old_ln = 0
    for line in patch.splitlines():
        m = HUNK_RE.match(line)
        if m:
            old_ln = int(m.group(1))
            continue
        if line.startswith("-") and not line.startswith("---"):
            touched_old_nums.add(old_ln)
            norm = normalize_code_line(line[1:])
            if is_meaningful_line(norm):
                deleted_code.add(norm)
            old_ln += 1
        elif line.startswith("+") and not line.startswith("+++"):
            # Pure insertion touches the current old-file position
            touched_old_nums.add(old_ln)
        elif line.startswith(" "):
            old_ln += 1
    return deleted_code, touched_old_nums


def gh_get(url: str, params=None):
    resp = requests.get(url, headers=HEADERS, params=params, timeout=20)
    if resp.status_code == 403 and "rate limit" in resp.text.lower():
        raise RuntimeError("GitHub API rate limit reached. Wait or retry later.")
    return resp


# --- 1. LOAD PHASE 2 SURVIVAL DATASET ---
df = pd.read_csv("data/step5_survival_metrics.csv")
candidates = df[df["had_bugfix_30d"] == 1].copy()
print(f"Loaded {len(df)} PRs total | Auditing {len(candidates)} PRs that had 30-day file-level bug-fixes...\n")

# Initialize new columns (NaN for PRs without tracked prod files, 0 for PRs with 0 file bugfixes)
has_prod = df["had_bugfix_30d"].notna()
df["szz_exact_hit"] = np.where(has_prod, 0, np.nan)
df["szz_hunk_hit"] = np.where(has_prod, 0, np.nan)
df["szz_bugfix_count"] = np.where(has_prod, 0, np.nan)
df["szz_bugfix_urls"] = ""
df["szz_bugfix_msgs"] = ""
df["szz_matched_line"] = ""

commit_cache = {}
audit_records = []

# --- 2. RUN LIGHTWEIGHT SZZ ON FLAGGED PRs ---
for count_idx, (row_idx, row) in enumerate(candidates.iterrows(), start=1):
    repo = row["repo_name"]
    pr_num = int(row["pr_number"])
    merged_dt = pd.to_datetime(row["merged_at"], format="ISO8601", utc=True, errors="coerce")
    if pd.isna(merged_dt):
        continue

    since_str = (merged_dt + timedelta(minutes=2)).strftime("%Y-%m-%dT%H:%M:%SZ")
    until_str = (merged_dt + timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%SZ")

    r_files = gh_get(f"https://api.github.com/repos/{repo}/pulls/{pr_num}/files?per_page=100")
    if r_files.status_code != 200:
        continue

    # Match exact same top-3 production .py files tracked in Step 5
    prod_files = [
        f for f in r_files.json()
        if f.get("filename", "").endswith(".py")
        and not is_test_file(f["filename"])
        and f.get("status") != "removed"
    ]
    prod_files.sort(key=lambda x: x.get("additions", 0), reverse=True)
    top_files = prod_files[:3]

    pr_file_diffs = {}
    for f in top_files:
        added_code, added_nums = parse_pr_added_lines(f.get("patch", ""))
        if added_nums:
            pr_file_diffs[f["filename"]] = (added_code, added_nums)

    if not pr_file_diffs:
        continue

    # Find 30-day bug-fix commits touching those files
    bugfix_shas = {}
    for fname in pr_file_diffs:
        r_c = gh_get(
            f"https://api.github.com/repos/{repo}/commits",
            params={"path": fname, "since": since_str, "until": until_str, "per_page": 30},
        )
        if r_c.status_code != 200:
            continue
        for c in r_c.json():
            sha = c.get("sha")
            msg = (c.get("commit", {}).get("message") or "").splitlines()[0]
            if sha and not msg.startswith("Merge ") and BUGFIX_RE.search(msg):
                bugfix_shas[sha] = msg

    exact_hit = 0
    hunk_hit = 0
    matched_commits = []
    matched_msgs = []
    sample_line = ""

    for sha, msg in bugfix_shas.items():
        cache_key = (repo, sha)
        if cache_key not in commit_cache:
            r_det = gh_get(f"https://api.github.com/repos/{repo}/commits/{sha}")
            commit_cache[cache_key] = r_det.json().get("files", []) if r_det.status_code == 200 else []
            time.sleep(0.03)

        c_files = {cf.get("filename"): cf.get("patch", "") for cf in commit_cache[cache_key]}
        commit_exact = False
        commit_hunk = False

        for fname, (added_code, added_nums) in pr_file_diffs.items():
            if fname not in c_files:
                continue
            deleted_code, touched_old_nums = parse_bugfix_touched_lines(c_files[fname])

            # Check 1: Strict exact line-content modification/deletion
            common_lines = added_code.intersection(deleted_code)
            if common_lines:
                commit_exact = True
                commit_hunk = True
                if not sample_line:
                    sample_line = next(iter(common_lines))[:100]

            # Check 2: Hunk proximity (±2 lines around lines added by the PR)
            expanded_pr_nums = {ln + d for ln in added_nums for d in (-2, -1, 0, 1, 2)}
            if touched_old_nums.intersection(expanded_pr_nums):
                commit_hunk = True

        if commit_exact:
            exact_hit = 1
        if commit_hunk:
            hunk_hit = 1
            url = f"https://github.com/{repo}/commit/{sha[:10]}"
            matched_commits.append(url)
            matched_msgs.append(msg[:90])

    df.at[row_idx, "szz_exact_hit"] = exact_hit
    df.at[row_idx, "szz_hunk_hit"] = hunk_hit
    df.at[row_idx, "szz_bugfix_count"] = len(matched_commits)
    df.at[row_idx, "szz_bugfix_urls"] = " | ".join(matched_commits[:3])
    df.at[row_idx, "szz_bugfix_msgs"] = " | ".join(matched_msgs[:3])
    df.at[row_idx, "szz_matched_line"] = sample_line

    if exact_hit == 1:
        audit_records.append({
            "agent": row["agent"],
            "group": row["group"],
            "repo": repo,
            "pr_url": f"https://github.com/{repo}/pull/{pr_num}",
            "merge_hrs": row["hours_to_merge"],
            "comments": int(row["review_comments"]),
            "has_tests": int(row["has_tests"]),
            "mi_delta": row["avg_mi_delta"],
            "bugfix_url": matched_commits[0] if matched_commits else "",
            "bugfix_msg": matched_msgs[0] if matched_msgs else "",
            "broken_line": sample_line,
        })

    if count_idx % 20 == 0 or count_idx == len(candidates):
        print(f"  Audited {count_idx}/{len(candidates)} flagged PRs... (confirmed strict SZZ hits so far: {len(audit_records)})")

os.makedirs("data", exist_ok=True)
os.makedirs("results", exist_ok=True)
df.to_csv("data/step7_szz_line_metrics.csv", index=False)

# --- 3. STATISTICAL COMPARISON: FILE-LEVEL vs LINE-LEVEL SZZ ---
valid = df.dropna(subset=["had_bugfix_30d"]).copy()
print("\n=== PHASE 3: FILE-LEVEL vs. LINE-LEVEL SZZ 30-DAY BUG-FIX RATES ===")
print(f"{'Author Group':<15} | {'n':>3} | {'File-Level':>10} | {'SZZ Hunk':>10} | {'SZZ Exact':>10} | {'p (Exact vs Human)'}")
print("-" * 80)

h_valid = valid[valid["group"] == "Human"]
h_ex_yes, h_ex_no = int(h_valid["szz_exact_hit"].sum()), int((h_valid["szz_exact_hit"] == 0).sum())

summary_rows = []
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
    if label in {"Human", "OpenAI_Codex", "Devin", "Copilot", "Cursor", "Claude_Code"} and n >= 9:
        summary_rows.append((label, n, f_rate, hk_rate, ex_rate))

# --- 4. SAVE TOP CONFIRMED CASES FOR OPTION 2 (QUALITATIVE AUDIT) ---
audit_df = pd.DataFrame(audit_records)
out_txt = ["=== CONFIRMED LINE-LEVEL BROKEN PRs FOR QUALITATIVE AUDIT (OPTION 2) ===\n"]
if not audit_df.empty:
    # Show Agent hits first, sorted by fastest merge (rubber-stamped bugs first)
    agent_hits = audit_df[audit_df["group"] == "Agent"].sort_values("merge_hrs")
    human_hits = audit_df[audit_df["group"] == "Human"].sort_values("merge_hrs")

    out_txt.append(f"Total strict line-level SZZ hits: {len(audit_df)} ({len(agent_hits)} Agent, {len(human_hits)} Human)\n")
    out_txt.append("--- TOP CONFIRMED AI-AGENT LINE-LEVEL BUGS ---")
    for _, r in agent_hits.head(10).iterrows():
        out_txt.append(
            f"[{r['agent']}] PR: {r['pr_url']}\n"
            f"   Merge: {r['merge_hrs']:.2f}h | Comments: {r['comments']} | Tests: {r['has_tests']} | MI Delta: {r['mi_delta']:.2f}\n"
            f"   Bug-Fix Commit: {r['bugfix_url']} -> \"{r['bugfix_msg']}\"\n"
            f"   Modified/Deleted PR Line: {r['broken_line']}\n"
        )

    out_txt.append("--- SAMPLE CONFIRMED HUMAN LINE-LEVEL BUGS (FOR COMPARISON) ---")
    for _, r in human_hits.head(3).iterrows():
        out_txt.append(
            f"[Human] PR: {r['pr_url']}\n"
            f"   Merge: {r['merge_hrs']:.2f}h | Comments: {r['comments']} | Tests: {r['has_tests']}\n"
            f"   Bug-Fix Commit: {r['bugfix_url']} -> \"{r['bugfix_msg']}\"\n"
            f"   Modified/Deleted PR Line: {r['broken_line']}\n"
        )

with open("results/szz_audit_candidates.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(out_txt))

print("\n" + "\n".join(out_txt[:12]))
print("Full audit list saved to results/szz_audit_candidates.txt")

# --- 5. GENERATE FIGURE 3: FILE-LEVEL vs LINE-LEVEL SZZ ---
fig, ax = plt.subplots(figsize=(11, 5.5))
labels = [f"{r[0]}\n(n={r[1]})" for r in summary_rows]
x = np.arange(len(labels))
w = 0.26

b1 = ax.bar(x - w, [r[2] for r in summary_rows], width=w, label="File-Level Bug-Fix (Phase 2)", color="#B0C4DE")
b2 = ax.bar(x,     [r[3] for r in summary_rows], width=w, label="SZZ Hunk-Level (±2 lines)", color="#4C72B0")
b3 = ax.bar(x + w, [r[4] for r in summary_rows], width=w, label="SZZ Strict Line-Modified", color="#C44E52")

ax.set_ylabel("PRs Requiring Bug-Fix Within 30 Days (%)")
ax.set_title("File-Level Churn Overestimates True Faults: Naive File-Level vs. Line-Level SZZ Attribution", fontweight="bold")
ax.set_xticks(x)
ax.set_xticklabels(labels)
ax.set_ylim(0, max(r[2] for r in summary_rows) + 15)
ax.legend()
ax.grid(axis="y", linestyle="--", alpha=0.4)

for bars in (b1, b2, b3):
    for bar in bars:
        h = bar.get_height()
        ax.text(bar.get_x() + bar.get_width() / 2, h + 1.0, f"{h:.0f}%", ha="center", va="bottom", fontsize=8)

plt.tight_layout()
plt.savefig("results/fig3_file_vs_szz_rework.png", dpi=200)
print("Saved Figure 3 to results/fig3_file_vs_szz_rework.png")