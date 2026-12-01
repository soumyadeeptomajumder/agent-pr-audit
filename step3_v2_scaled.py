import ast
import hashlib
import os
import time
from collections import Counter
from urllib.parse import quote

import pandas as pd
import requests
from radon.complexity import cc_visit
from radon.metrics import mi_visit

# --- PHASE 2 CONFIGURATION ---
TOKEN = os.environ.get("GITHUB_TOKEN")
if not TOKEN:
    raise SystemExit(
        'GITHUB_TOKEN is required for Phase 2 scaling.\n'
        'Run in PowerShell first:\n'
        '  $env:GITHUB_TOKEN = "your_github_token_here"\n'
        'Then run: python step3_v2_scaled.py'
    )

TARGET_TASKS = {"fix", "feat", "refactor"}
MAX_PAIRS = 250          # Up to 500 balanced PRs (~1,000 API calls, well within 5,000/hr)
MAX_PER_REPO = 40
CHECKPOINT_CSV = "data/phase2_checkpoint.csv"
FINAL_CSV = "data/step3_code_metrics.csv"

HEADERS = {
    "Accept": "application/vnd.github+json",
    "Authorization": f"Bearer {TOKEN}",
    "User-Agent": "agent-pr-audit-research-v2",
}


class ASTNormalizer(ast.NodeTransformer):
    """Masks identifier names to detect Type-2 (renamed) code clones."""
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
                if len(node.body) >= 4:
                    norm = ASTNormalizer().visit(ast.fix_missing_locations(node))
                    h = hashlib.md5(ast.dump(norm).encode("utf-8")).hexdigest()
                    func_hashes.append(h)
    except Exception:
        pass

    return avg_cc, max_cc, mi, func_hashes


def count_test_assertions(code: str):
    if not code.strip():
        return 0, 0
    try:
        tree = ast.parse(code)
    except Exception:
        return 0, 0

    test_funcs, assertions = 0, 0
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
        raise RuntimeError("GitHub API rate limit reached. Progress is saved in checkpoint—re-run later.")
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
        return None

    prod_added, test_added = 0, 0
    cc_deltas, mi_deltas = [], []
    all_before_hashes, all_after_hashes = [], []
    total_test_funcs, total_assertions = 0, 0

    for f in py_files[:15]:
        fname = f["filename"]
        status = f.get("status", "modified")
        added = f.get("additions", 0)

        before_code = "" if status == "added" else fetch_raw_file(repo, base_sha, fname)
        after_code = "" if status == "removed" else fetch_raw_file(repo, after_sha, fname)

        if is_test_file(fname):
            test_added += added
            tf, ta = count_test_assertions(after_code)
            total_test_funcs += tf
            total_assertions += ta
        else:
            prod_added += added
            b_cc, _, b_mi, b_hashes = analyze_python_code(before_code)
            a_cc, _, a_mi, a_hashes = analyze_python_code(after_code)
            all_before_hashes.extend(b_hashes)
            all_after_hashes.extend(a_hashes)
            if status == "modified" and b_mi is not None and a_mi is not None:
                cc_deltas.append(a_cc - b_cc)
                mi_deltas.append(a_mi - b_mi)

    # STRICT DELTA-ONLY TYPE-2 CLONES (fixes pre-existing clone overcounting)
    before_counts = Counter(all_before_hashes)
    after_counts = Counter(all_after_hashes)
    new_clones = sum(
        max(0, (after_counts[h] - 1) - max(0, before_counts[h] - 1))
        for h in after_counts
    )
    pre_existing_clones = sum(max(0, c - 1) for c in before_counts.values())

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
        "duplicate_funcs_in_pr": new_clones,          # Strictly newly introduced clones
        "pre_existing_clones": pre_existing_clones,   # Logged separately for transparency
        "assertions_per_test": total_assertions / total_test_funcs if total_test_funcs > 0 else None,
        "review_comments": pr_data.get("review_comments", 0),
    }


# --- 1. BUILD SCALED BALANCED QUEUE ---
agent_df = pd.read_csv("data/python_agent_prs_enriched.csv")
human_df = pd.read_csv("data/python_human_prs_enriched.csv")
agent_df = agent_df[agent_df["task_type"].isin(TARGET_TASKS)].copy()
human_df = human_df[human_df["task_type"].isin(TARGET_TASKS)].copy()

repo_counts = pd.concat(
    [
        agent_df["repo_name"].value_counts().rename("a"),
        human_df["repo_name"].value_counts().rename("h"),
    ],
    axis=1,
).fillna(0).astype(int)
repo_counts["min_pair"] = repo_counts[["a", "h"]].min(axis=1)
repo_counts = repo_counts[repo_counts["min_pair"] >= 1].sort_values("min_pair", ascending=False)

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

# --- 2. LOAD CHECKPOINT IF RESUMING ---
results = []
done_keys = set()
if os.path.exists(CHECKPOINT_CSV):
    prev = pd.read_csv(CHECKPOINT_CSV)
    results = prev.to_dict("records")
    done_keys = set(zip(prev["repo_name"], prev["pr_number"]))
    print(f"Resuming from checkpoint: {len(results)} PRs already analyzed.")

print(f"Target queue: {len(queue)} balanced PRs ({pairs_collected} Agent + {pairs_collected} Human).")

# --- 3. EXECUTE WITH AUTO-CHECKPOINT EVERY 25 PRs ---
for idx, (repo, num, grp, ag, ttype) in enumerate(queue, start=1):
    if (repo, num) in done_keys:
        continue
    print(f"[{idx}/{len(queue)}] {grp:<5} | {repo}#{num} ({ttype})...", end=" ", flush=True)
    try:
        res = analyze_pr(repo, num, grp, ag, ttype)
        if res:
            results.append(res)
            print(f"OK (new_clones={res['duplicate_funcs_in_pr']}, tests={res['has_tests']})")
        else:
            print("Skipped (no .py files)")
    except RuntimeError as e:
        print(f"\nPAUSED: {e}")
        break
    except Exception as e:
        print(f"Error: {e}")

    if idx % 25 == 0 and results:
        pd.DataFrame(results).to_csv(CHECKPOINT_CSV, index=False)
    time.sleep(0.05)

out_df = pd.DataFrame(results)
out_df.to_csv(CHECKPOINT_CSV, index=False)
out_df.to_csv(FINAL_CSV, index=False)
print(f"\nPhase 2 complete! Saved {len(out_df)} valid Python PRs to {FINAL_CSV}")