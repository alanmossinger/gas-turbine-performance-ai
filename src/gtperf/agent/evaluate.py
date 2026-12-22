"""Run the agent on labelled cases and score it.

python -m gtperf.agent.evaluate practice
"""

import sys
from concurrent.futures import ThreadPoolExecutor

import pandas as pd

from gtperf.agent.reconcile import investigate, start_client
from gtperf.agent.review_queue import load_queue
from gtperf.config import INTERIM_DIR
from gtperf.scoring import compare_agent, load_open_labels

RUNS_PATH = INTERIM_DIR / "agent" / "runs.parquet"
WORKERS = 4  # cases investigated at the same time
MAX_TOTAL_USD = 1.20  # no new case starts above this


def save_runs(runs: list[dict]) -> None:
    """Add the status, steps and cost of each run to the runs table."""
    table = pd.DataFrame(runs).drop(columns="answers")
    if RUNS_PATH.exists():
        table = pd.concat([pd.read_parquet(RUNS_PATH), table], ignore_index=True)
    RUNS_PATH.parent.mkdir(parents=True, exist_ok=True)
    table.to_parquet(RUNS_PATH, index=False)


def run_cases(case_ids: list[str], client: object) -> list[dict]:
    """Investigate each case, several at a time, until the money limit."""
    runs = []

    def run(case_id: str) -> None:
        if sum(result["cost_usd"] for result in runs) < MAX_TOTAL_USD:
            runs.append(investigate(case_id, client))

    with ThreadPoolExecutor(WORKERS) as pool:
        list(pool.map(run, case_ids))
    return runs


if __name__ == "__main__":
    if sys.argv[1:] not in (["practice"], ["test"]):
        sys.exit("Give one split: practice or test")
    labels = load_open_labels(sys.argv[1])
    compared = compare_agent(labels, load_queue())
    todo = compared.loc[compared["outcome"] == "no answer", "case_id"].unique()
    if len(todo):
        runs = run_cases(list(todo), start_client())
        save_runs(runs)
        print(pd.DataFrame(runs).drop(columns="answers").to_string(index=False))
    compared = compare_agent(labels, load_queue())
    print(compared.to_string(index=False))
    print(compared["outcome"].value_counts().to_string())
