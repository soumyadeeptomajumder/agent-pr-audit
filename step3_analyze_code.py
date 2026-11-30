import ast
import hashlib
import os
import time
from urllib.parse import quote

import pandas as pd
import requests
from radon.complexity import cc_visit
from radon.metrics import mi_visit
from scipy.stats import mannwhitneyu

# --- CONFIGURATION ---
TOKEN = os.environ.get("GITHUB_TOKEN")  # Optional for pilot; required for full run
TARGET_TASKS = {"fix", "feat", "refactor"}
# Without a token, GitHub allows 60 API calls/hr (2 calls per PR -> max 24 PRs safely)
MAX_PAIRS = 100 if TOKEN else 12
MAX_PER_REPO = 15 if TOKEN else 2
OUTPUT_CSV = "data/step3_code_metrics.csv"

HEADERS = {
    "Accept": "application/vnd.github+json",
    "User-Agent": "agent-pr-audit-research",
}
if TOKEN:
    HEADERS["Authorization"] = f"Bearer {TOKEN}"
    print(f"GitHub Token detected -> Running FULL study (up to {MAX_PAIRS * 2} PRs).")
else:
    print(f"No GITHUB_TOKEN set -> Running PILOT mode (up to {MAX_PAIRS * 2} PRs).")


# --- HELPER FUNCTIONS FOR AST & CODE QUALITY ---
class ASTNormalizer(ast.NodeTransformer):
    """Replaces identifier names to detect Type-2 (renamed) code clones."""
    def visit_Name(self, node):
        return ast.copy_location(ast.Name(id="VAR", ctx=node.ctx), node)

    def visit_arg(self, node):
        return ast.copy_location(ast.arg(arg="ARG", annotation=None), node)

    def visit_FunctionDef(self, node):
        node.name = "FUNC"
        node.decorator_list = []
        self.generic_visit(node)
        return node

    def visit_AsyncFunctionDef(self, node):
        node.name = "FUNC"
        node.decorator_list = []
        self.generic_visit(node)
        return node


def is_test_file(filepath: str) -> bool:
    parts = filepath.lower().split("/")
    name = parts[-1]
    return (
        "test" in parts[:-1]
        or "tests" in parts[:-1]
        or name.startswith("test_")
        or name.endswith("_test.py")
    )


def fetch_raw_file(repo: str, sha: str, filepath: str) -> str:
    if not sha:
        return ""
    url = f"https://raw.githubusercontent.com/{repo}/{sha}/{quote(filepath)}"
    try:
        resp = requests.get(url, timeout=15)
        if resp.status_code == 200:
            return resp.text
    except requests.RequestException:
        pass
    return ""


def analyze_python_code(code: str):
    """Return (avg_cc, max_cc, mi_score, func_hashes) for a Python source string."""
    if not code.strip():
        return 0.0, 0.0, None, []
    try:
        blocks = cc_visit(code)
        ccs = [b.complexity for b in blocks]
        avg_cc = sum(ccs) / len(ccs) if ccs else 0.0
        max_cc = max(ccs) if ccs else 0.0
        mi = float(mi_visit(code, multi=True))
    except Exception:
        avg_cc, max_cc, mi = 0.0, 0.0, None

    func_hashes = []
    try:
        tree = ast.parse(code)
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                # Only hash non-trivial functions (at least 4 statements)
                if len(node.body) >= 4:
                    norm = ASTNormalizer().visit(ast.fix_missing_locations(node))
                    h = hashlib.md5(ast.dump(norm).encode("utf-8")).hexdigest()
                    func_hashes.append(h)
    except Exception:
        pass

    return avg_cc, max_cc, mi, func_hashes


def count_test_assertions(code: str):
    """Count test functions and assertion statements in a test .py file."""
    if not code.strip():
        return 0, 0
    try:
        tree = ast.parse(code)
    except Exception:
        return 0, 0

    test_funcs = 0
    assertions = 0
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
            test_funcs += 1
        elif isinstance(node, ast.Assert):
            assertions += 1
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr.startswith("assert") or node.func.attr == "raises":
                assertions += 1
    return test_funcs, assertions


def analyze_pr(repo: str, pr_number: int, group: str, agent_name: str, task_type: str):
    pr_url = f"https://api.github.com/repos/{repo}/pulls/{pr_number}"
    files_url = f"{pr_url}/files?per_page=100"

    r_pr = requests.get(pr_url, headers=HEADERS, timeout=15)
    if r_pr.status_code == 403:
        raise RuntimeError("GitHub API rate limit reached. Set a free GITHUB_TOKEN to continue.")
    if r_pr.status_code != 200:
        return None
    pr_data = r_pr.json()

    r_files = requests.get(files_url, headers=HEADERS, timeout=15)
    if r_files.status_code != 200:
        return None
    files = r_files.json()

    base_sha = pr_data.get("base", {}).get("sha")
    after_sha = pr_data.get("merge_commit_sha") or pr_data.get("head", {}).get("sha")

    py_files = [f for f in files if f.get("filename", "").endswith(".py")]
    if not py_files:
        return None  # Skip PRs that didn't actually touch Python code

    prod_added, prod_deleted = 0, 0
    test_added, test_deleted = 0, 0
    cc_deltas, mi_deltas = [], []
    all_after_hashes = []
    total_test_funcs, total_assertions = 0, 0

    # Cap at 15 Python files per PR to avoid giant auto-generated commits
    for f in py_files[:15]:
        fname = f["filename"]
        status = f.get("status", "modified")
        added = f.get("additions", 0)
        deleted = f.get("deletions", 0)

        before_code = "" if status == "added" else fetch_raw_file(repo, base_sha, fname)
        after_code = "" if status == "removed" else fetch_raw_file(repo, after_sha, fname)

        if is_test_file(fname):
            test_added += added
            test_deleted += deleted
            tf, ta = count_test_assertions(after_code)
            total_test_funcs += tf
            total_assertions += ta
        else:
            prod_added += added
            prod_deleted += deleted
            b_cc, _, b_mi, _ = analyze_python_code(before_code)
            a_cc, _, a_mi, a_hashes = analyze_python_code(after_code)
            all_after_hashes.extend(a_hashes)
            if status == "modified" and b_mi is not None and a_mi is not None:
                cc_deltas.append(a_cc - b_cc)
                mi_deltas.append(a_mi - b_mi)

    # Intra-PR Type-2 clone count: how many non-trivial functions repeat the same AST structure
    duplicate_funcs = len(all_after_hashes) - len(set(all_after_hashes))

    return {
        "repo_name": repo,
        "pr_number": pr_number,
        "group": group,
        "agent": agent_name,
        "task_type": task_type,
        "py_files_changed": len(py_files),
        "prod_lines_added": prod_added,
        "test_lines_added": test_added,
        "has_tests": int(test_added > 0),
        "test_code_ratio": test_added / (prod_added + test_added) if (prod_added + test_added) > 0 else 0.0,
        "avg_cc_delta": sum(cc_deltas) / len(cc_deltas) if cc_deltas else 0.0,
        "avg_mi_delta": sum(mi_deltas) / len(mi_deltas) if mi_deltas else 0.0,
        "duplicate_funcs_in_pr": duplicate_funcs,
        "assertions_per_test": total_assertions / total_test_funcs if total_test_funcs > 0 else None,
        "review_comments": pr_data.get("review_comments", 0),
    }


# --- 1. BUILD BALANCED PAIRED SAMPLE ---
agent_df = pd.read_csv("data/python_agent_prs_enriched.csv")
human_df = pd.read_csv("data/python_human_prs_enriched.csv")

agent_df = agent_df[agent_df["task_type"].isin(TARGET_TASKS)].copy()
human_df = human_df[human_df["task_type"].isin(TARGET_TASKS)].copy()

# Pick repos that have BOTH agent and human code PRs, ranked by balanced pair count
repo_counts = pd.concat(
    [
        agent_df["repo_name"].value_counts().rename("a"),
        human_df["repo_name"].value_counts().rename("h"),
    ],
    axis=1,
).fillna(0).astype(int)
repo_counts["min_pair"] = repo_counts[["a", "h"]].min(axis=1)
repo_counts = repo_counts[repo_counts["min_pair"] >= 2].sort_values("min_pair", ascending=False)

queue = []
pairs_collected = 0
for repo, row in repo_counts.iterrows():
    if pairs_collected >= MAX_PAIRS:
        break
    take = min(row["min_pair"], MAX_PER_REPO, MAX_PAIRS - pairs_collected)
    a_sample = agent_df[agent_df["repo_name"] == repo].sample(n=take, random_state=42)
    h_sample = human_df[human_df["repo_name"] == repo].sample(n=take, random_state=42)

    for _, r in a_sample.iterrows():
        queue.append((repo, int(r["number"]), "Agent", r["agent"], r["task_type"]))
    for _, r in h_sample.iterrows():
        queue.append((repo, int(r["number"]), "Human", "Human", r["task_type"]))
    pairs_collected += take

print(f"Queued {len(queue)} balanced PRs ({pairs_collected} Agent + {pairs_collected} Human) across repos.")

# --- 2. RUN ANALYSIS WITH AUTO-SAVE ---
results = []
for idx, (repo, num, grp, ag, ttype) in enumerate(queue, start=1):
    print(f"[{idx}/{len(queue)}] Analyzing {grp:<5} | {repo}#{num} ({ttype})...", end=" ", flush=True)
    try:
        res = analyze_pr(repo, num, grp, ag, ttype)
        if res:
            results.append(res)
            print(f"OK (py_files={res['py_files_changed']}, has_tests={res['has_tests']}, dup_funcs={res['duplicate_funcs_in_pr']})")
        else:
            print("Skipped (no .py files)")
    except RuntimeError as e:
        print(f"\nSTOPPED: {e}")
        break
    except Exception as e:
        print(f"Error: {e}")
    time.sleep(0.2)

out_df = pd.DataFrame(results)
out_df.to_csv(OUTPUT_CSV, index=False)
print(f"\nSaved {len(out_df)} analyzed PRs to {OUTPUT_CSV}")

# --- 3. PRINT EMPIRICAL SUMMARY & MANN-WHITNEY U TESTS ---
if len(out_df) >= 6 and set(out_df["group"]) == {"Agent", "Human"}:
    print("\n=== STEP 3 EMPIRICAL COMPARISON (AGENT vs HUMAN) ===")
    metrics = [
        ("prod_lines_added", "Prod Lines Added (Median)"),
        ("has_tests", "PR Includes Tests (Rate)"),
        ("test_code_ratio", "Test-to-Code Ratio (Mean)"),
        ("avg_cc_delta", "Complexity Delta (Mean)"),
        ("avg_mi_delta", "Maintainability Delta (Mean)"),
        ("duplicate_funcs_in_pr", "Type-2 Clones in PR (Mean)"),
        ("assertions_per_test", "Assertions per Test (Median)"),
        ("review_comments", "Inline Review Comments (Mean)"),
    ]
    a_df = out_df[out_df["group"] == "Agent"]
    h_df = out_df[out_df["group"] == "Human"]

    for col, label in metrics:
        a_vals = a_df[col].dropna()
        h_vals = h_df[col].dropna()
        if len(a_vals) < 2 or len(h_vals) < 2:
            continue
        stat_fn = "median" if "Median" in label else "mean"
        a_score = getattr(a_vals, stat_fn)()
        h_score = getattr(h_vals, stat_fn)()
        try:
            _, p_val = mannwhitneyu(a_vals, h_vals, alternative="two-sided")
            p_str = f"p={p_val:.4f}"
        except ValueError:
            p_str = "p=N/A"
        print(f"{label:<32} | Agent: {a_score:6.2f} | Human: {h_score:6.2f} | {p_str}")