import pandas as pd

BASE = "hf://datasets/hao-li/AIDev@v3"

# 1. Load the clean CSVs you saved in Step 1
agent_df = pd.read_csv("data/python_agent_prs.csv")
human_df = pd.read_csv("data/python_human_prs.csv")

# Extract readable "owner/repo" names from the API URL
for df in (agent_df, human_df):
    df["repo_name"] = df["repo_url"].str.replace(
        "https://api.github.com/repos/", "", regex=False
    )
    created = pd.to_datetime(df["created_at"], format="ISO8601", utc=True, errors="coerce")
    merged = pd.to_datetime(df["merged_at"], format="ISO8601", utc=True, errors="coerce")
    df["hours_to_merge"] = (merged - created).dt.total_seconds() / 3600.0

# 2. First empirical comparison: Time to Merge
print("=== TIME TO MERGE (HOURS) ===")
print(f"AI-Agent PRs -> Median: {agent_df['hours_to_merge'].median():.2f} hrs | Mean: {agent_df['hours_to_merge'].mean():.2f} hrs")
print(f"Human PRs    -> Median: {human_df['hours_to_merge'].median():.2f} hrs | Mean: {human_df['hours_to_merge'].mean():.2f} hrs")

# 3. Join task types (feat, fix, test, refactor, docs, etc.)
print("\nDownloading task-type labels...")
agent_tasks = pd.read_parquet(f"{BASE}/pr_task_type.parquet")
human_tasks = pd.read_parquet(f"{BASE}/human_pr_task_type.parquet")

def attach_task_type(pr_df, task_df):
    id_col = "id" if "id" in task_df.columns else "pr_id"
    type_col = "type" if "type" in task_df.columns else [c for c in task_df.columns if "type" in c.lower()][0]
    merged = pr_df.merge(
        task_df[[id_col, type_col]].rename(columns={id_col: "id", type_col: "task_type"}),
        on="id",
        how="left",
    )
    return merged

agent_df = attach_task_type(agent_df, agent_tasks)
human_df = attach_task_type(human_df, human_tasks)

print("\n=== TASK TYPE BREAKDOWN (%) ===")
task_compare = pd.DataFrame({
    "Agent_Count": agent_df["task_type"].value_counts(),
    "Agent_%": (agent_df["task_type"].value_counts(normalize=True) * 100).round(1),
    "Human_Count": human_df["task_type"].value_counts(),
    "Human_%": (human_df["task_type"].value_counts(normalize=True) * 100).round(1),
}).fillna(0)
print(task_compare.sort_values("Agent_Count", ascending=False))

# 4. Find the best 15 Python repositories that have BOTH rich agent and human activity
agent_counts = agent_df["repo_name"].value_counts().rename("agent_prs")
human_counts = human_df["repo_name"].value_counts().rename("human_prs")

repo_summary = pd.concat([agent_counts, human_counts], axis=1).fillna(0).astype(int)
repo_summary["min_pair"] = repo_summary[["agent_prs", "human_prs"]].min(axis=1)
repo_summary = repo_summary.sort_values(
    by=["min_pair", "agent_prs"], ascending=False
)

print("\n=== TOP 15 SHARED PYTHON REPOSITORIES ===")
print(repo_summary.head(15))

# Save enriched tables for Step 3
agent_df.to_csv("data/python_agent_prs_enriched.csv", index=False)
human_df.to_csv("data/python_human_prs_enriched.csv", index=False)
repo_summary.to_csv("data/top_python_repos.csv")

# 5. Print sample links from the #1 repo so you can inspect real PRs on GitHub
top_repo = repo_summary.index[0]
print(f"\n=== SAMPLE PRs TO OPEN IN YOUR BROWSER ({top_repo}) ===")
print("AI-Agent PRs:")
for _, row in agent_df[agent_df["repo_name"] == top_repo].head(3).iterrows():
    url = row.get("html_url", f"https://github.com/{top_repo}/pull/{row['number']}")
    print(f"  [{row['agent']} | {row['task_type']}] {url}")

print("Human PRs:")
for _, row in human_df[human_df["repo_name"] == top_repo].head(3).iterrows():
    url = row.get("html_url", f"https://github.com/{top_repo}/pull/{row['number']}")
    print(f"  [Human | {row['task_type']}] {url}")