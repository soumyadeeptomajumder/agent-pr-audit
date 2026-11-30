import os
import pandas as pd

os.makedirs("data", exist_ok=True)

BASE = "hf://datasets/hao-li/AIDev@v3"

print("1. Downloading curated AIDev v3 tables...")
repos = pd.read_parquet(f"{BASE}/repository.parquet")
agent_prs = pd.read_parquet(f"{BASE}/pull_request.parquet")
human_prs = pd.read_parquet(f"{BASE}/human_pull_request.parquet")

print(f"Loaded {len(repos):,} repos | {len(agent_prs):,} agent PRs | {len(human_prs):,} human PRs")
print("Repo columns:", repos.columns.tolist())
print("Agent PR columns:", agent_prs.columns.tolist())

# 2. Keep only Python repositories
python_repos = repos[repos["language"] == "Python"]
py_repo_urls = set(python_repos["url"])

# 3. Filter both tables to Python repos and merged PRs only
# (We check merged_at is not null so we only study code that actually entered production)
py_agent = agent_prs[
    agent_prs["repo_url"].isin(py_repo_urls) & agent_prs["merged_at"].notna()
].copy()

py_human = human_prs[
    human_prs["repo_url"].isin(py_repo_urls) & human_prs["merged_at"].notna()
].copy()

# 4. Find repositories that have BOTH merged AI-agent PRs and merged human PRs
shared_repos = set(py_agent["repo_url"]).intersection(set(py_human["repo_url"]))
py_agent = py_agent[py_agent["repo_url"].isin(shared_repos)]
py_human = py_human[py_human["repo_url"].isin(shared_repos)]

print(f"\nShared Python repos: {len(shared_repos)}")
print(f"Merged Python Agent PRs: {len(py_agent):,}")
print(f"Merged Python Human PRs: {len(py_human):,}")

if "agent" in py_agent.columns:
    print("\nBreakdown by AI coding agent:")
    print(py_agent["agent"].value_counts())

# 5. Save your working subset locally
py_agent.to_csv("data/python_agent_prs.csv", index=False)
py_human.to_csv("data/python_human_prs.csv", index=False)
print("\nSaved clean datasets to data/python_agent_prs.csv and data/python_human_prs.csv")