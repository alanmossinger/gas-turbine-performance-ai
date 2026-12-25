"""The reviewer's decisions on the agent's proposals, kept as an audit log.

python -m gtperf.decisions publish   copies the log to a text file for the repository
python -m gtperf.decisions restore   starts a fresh copy of the project from that file
"""

import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from gtperf.agent.review_queue import (
    ANSWERS,
    QUEUE_LOCK,
    WAITING,
    load_queue,
    save_queue,
)
from gtperf.config import DATA_DIR, INTERIM_DIR

DECISIONS_PATH = INTERIM_DIR / "review" / "decisions.parquet"
PUBLISHED_PATH = DATA_DIR / "labels" / "decision_log.csv"
COLUMNS = [
    "time",
    "reviewer",
    "decision",
    "case_id",
    "field",
    "answer",
    "note",
    "run_id",
    "corrected_answer",
]


def load_decisions() -> pd.DataFrame:
    """Read every decision, oldest first; empty before the first one."""
    if not DECISIONS_PATH.exists():
        return pd.DataFrame(columns=COLUMNS)
    log = pd.read_parquet(DECISIONS_PATH)
    if "corrected_answer" not in log:  # a log from before corrections existed
        log["corrected_answer"] = ""
    return log[COLUMNS]


def save_decisions(decisions: pd.DataFrame) -> Path:
    """Write the log and return the file path."""
    DECISIONS_PATH.parent.mkdir(parents=True, exist_ok=True)
    decisions.to_parquet(DECISIONS_PATH, index=False)
    return DECISIONS_PATH


def publish_decisions() -> Path:
    """Copy the log to the published file, which only holds public case numbers."""
    load_decisions().to_csv(PUBLISHED_PATH, index=False)
    return PUBLISHED_PATH


def restore_decisions() -> int:
    """Start from the published log. A log that is already here is never replaced."""
    if DECISIONS_PATH.exists():
        raise FileExistsError("There is a decision log already. Nothing was changed.")
    published = pd.read_csv(PUBLISHED_PATH, dtype=str, keep_default_na=False)
    save_decisions(published[COLUMNS])
    return len(published)


def final_answers(decisions: pd.DataFrame) -> pd.DataFrame:
    """The latest answer a person gave for each case and field."""
    corrected = decisions["corrected_answer"] != ""
    final = decisions["corrected_answer"].where(corrected, decisions["answer"])
    settled = decisions.assign(final_answer=final)
    settled = settled[(decisions["decision"] == "approved") | corrected]
    return settled.drop_duplicates(["case_id", "field"], keep="last")


def rejected_without_answer(
    queue: pd.DataFrame, decisions: pd.DataFrame
) -> pd.DataFrame:
    """Rejected proposals whose field has no answer and no newer proposal."""
    done = pd.concat([final_answers(decisions), queue[queue["status"] == WAITING]])
    fields = pd.MultiIndex.from_frame(queue[["case_id", "field"]])
    has_answer = fields.isin(pd.MultiIndex.from_frame(done[["case_id", "field"]]))
    rejected = queue[(queue["status"] == "rejected") & ~has_answer]
    return rejected.drop_duplicates(["case_id", "field"], keep="last")


def decide(
    run_id: str,
    field: str,
    decision: str,
    reviewer: str,
    note: str,
    corrected: str = "",
) -> None:
    """Approve or reject one proposal and add the decision to the log.

    A rejection can carry the right answer. It can also be added later.
    """
    if decision not in ("approved", "rejected"):
        raise ValueError("The decision must be approved or rejected.")
    if not reviewer.strip():
        raise ValueError("Enter your name first.")
    if decision == "rejected" and not note.strip():
        raise ValueError("Say why you reject it.")
    if corrected and decision == "approved":
        raise ValueError("To approve, clear the corrected answer.")
    if corrected and corrected not in ANSWERS:
        raise ValueError("The corrected answer must be A, B, C or D.")
    with QUEUE_LOCK:
        queue = load_queue()
        this = (queue["run_id"] == run_id) & (queue["field"] == field)
        can_decide = queue["status"] == WAITING
        if corrected:
            later = rejected_without_answer(queue, load_decisions())
            can_decide |= queue.index.isin(later.index)
        this &= can_decide
        if this.sum() != 1:
            raise ValueError("This proposal is no longer waiting for review.")
        if corrected and corrected == queue.loc[this, "answer"].item():
            raise ValueError("This is the proposed answer. Approve it instead.")
        row = queue.loc[this, ["case_id", "field", "answer", "run_id"]].assign(
            time=datetime.now(UTC).isoformat(timespec="seconds"),
            reviewer=reviewer.strip(),
            decision=decision,
            note=note.strip(),
            corrected_answer=corrected,
        )
        log = pd.concat([load_decisions(), row[COLUMNS]], ignore_index=True)
        save_decisions(log)
        queue.loc[this, "status"] = decision
        save_queue(queue)


if __name__ == "__main__":
    if sys.argv[1:] == ["publish"]:
        print(f"saved {publish_decisions()}")
    elif sys.argv[1:] == ["restore"]:
        print(f"restored {restore_decisions()} decisions")
    else:
        sys.exit(__doc__)
