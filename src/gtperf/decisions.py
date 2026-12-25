"""The reviewer's decisions on the agent's proposals, kept as an audit log."""

from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from gtperf.agent.review_queue import QUEUE_LOCK, WAITING, load_queue, save_queue
from gtperf.config import INTERIM_DIR

DECISIONS_PATH = INTERIM_DIR / "review" / "decisions.parquet"
COLUMNS = [
    "time",
    "reviewer",
    "decision",
    "case_id",
    "field",
    "answer",
    "note",
    "run_id",
]


def load_decisions() -> pd.DataFrame:
    """Read every decision, oldest first; empty before the first one."""
    if not DECISIONS_PATH.exists():
        return pd.DataFrame(columns=COLUMNS)
    return pd.read_parquet(DECISIONS_PATH)


def save_decisions(decisions: pd.DataFrame) -> Path:
    """Write the log and return the file path."""
    DECISIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    decisions.to_parquet(DECISIONS_PATH, index=False)
    return DECISIONS_PATH


def decide(run_id: str, field: str, decision: str, reviewer: str, note: str) -> None:
    """Approve or reject one waiting proposal and add the decision to the log."""
    if decision not in ("approved", "rejected"):
        raise ValueError("The decision must be approved or rejected.")
    if not reviewer.strip():
        raise ValueError("Enter your name first.")
    if decision == "rejected" and not note.strip():
        raise ValueError("Say why you reject it.")
    with QUEUE_LOCK:
        queue = load_queue()
        this = (queue["run_id"] == run_id) & (queue["field"] == field)
        this &= queue["status"] == WAITING
        if this.sum() != 1:
            raise ValueError("This proposal is no longer waiting for review.")
        row = queue.loc[this, ["case_id", "field", "answer", "run_id"]].assign(
            time=datetime.now(UTC).isoformat(timespec="seconds"),
            reviewer=reviewer.strip(),
            decision=decision,
            note=note.strip(),
        )
        log = pd.concat([load_decisions(), row[COLUMNS]], ignore_index=True)
        save_decisions(log)
        queue.loc[this, "status"] = decision
        save_queue(queue)
