"""Score matches and conflict answers. The only module that reads the right answers."""

import pandas as pd

from gtperf.agent.review_queue import load_queue
from gtperf.config import DATA_DIR, INTERIM_DIR
from gtperf.matching import RULES, load_systems, match_records
from gtperf.resolving import apply_rules, load_exceptions


def load_answer_key() -> pd.Series:
    """The true customer for every record ID, in every made-up system."""
    key = pd.read_parquet(INTERIM_DIR / "synthetic_key" / "customers.parquet")
    return key.set_index("source_id")["enterprise_id"]


def score_matches(result: pd.DataFrame, crm: pd.DataFrame, true_id: pd.Series) -> dict:
    """Count right, wrong and missed matches, and turn them into rates."""
    truth = result["source_id"].map(true_id)
    matched = result["crm_id"].notna()
    right = matched & (result["crm_id"].map(true_id) == truth)
    wrong = matched & ~right
    in_crm = truth.isin(crm["source_id"].map(true_id))
    return {
        "records": len(result),
        "right": int(right.sum()),
        "wrong": int(wrong.sum()),
        "missed": int((in_crm & ~matched).sum()),
        "precision": right.sum() / matched.sum() if matched.any() else float("nan"),
        "recall": right.sum() / in_crm.sum() if in_crm.any() else float("nan"),
        "false_merge_rate": wrong.sum() / len(result),
    }


def score_rules() -> pd.DataFrame:
    """The score after each rule is added, for ERP and project records together."""
    tables, true_id = load_systems(), load_answer_key()
    records = pd.concat([tables["erp"], tables["projects"]], ignore_index=True)
    scores = {}
    for n in range(1, len(RULES) + 1):
        result = match_records(records, tables["crm"], RULES[:n])
        scores[" + ".join(RULES[:n])] = score_matches(result, tables["crm"], true_id)
    return pd.DataFrame(scores).T


def load_labels(split: str) -> pd.DataFrame:
    """The labelled Florida conflicts in one split, "practice" or "test"."""
    path = DATA_DIR / "labels" / "florida_labels.csv"
    labels = pd.read_csv(path, dtype=str, keep_default_na=False)
    return labels[labels["split"] == split]


def score_answers(answers: pd.DataFrame, labels: pd.DataFrame, truth: str) -> dict:
    """Compare answers with one label column; "D" means left undecided."""
    both = labels.merge(answers, on=["case_id", "field"], how="left")
    right = both["answer"] == both[truth]
    undecided = both["answer"] == "D"
    return {
        "labels": len(both),
        "right": int(right.sum()),
        "wrong": int((~right & ~undecided).sum()),
        "undecided_but_solvable": int((~right & undecided).sum()),
    }


def score_conflict_rules() -> pd.DataFrame:
    """The rules' score on each split, against both label columns."""
    answers = apply_rules(load_exceptions())
    truths = {"tables": "draft_from_tables", "documents": "draft_with_documents"}
    scores = {
        (split, name): score_answers(answers, load_labels(split), column)
        for split in ("practice", "test")
        for name, column in truths.items()
    }
    return pd.DataFrame(scores).T


def load_open_labels(split: str) -> pd.DataFrame:
    """The labels of the fields that the rules left for the agent."""
    answers = apply_rules(load_exceptions())
    left = answers.loc[answers["answer"] == "D", ["case_id", "field"]]
    return load_labels(split).merge(left, on=["case_id", "field"])


def compare_agent(labels: pd.DataFrame, queue: pd.DataFrame) -> pd.DataFrame:
    """Each label next to the agent's latest answer, and what that answer counts as."""
    key = ["case_id", "field"]
    latest = queue[queue["status"] != "replaced"].drop_duplicates(key, keep="last")
    both = labels.merge(latest[[*key, "answer"]], on=key, how="left")
    truth, answer = both["draft_with_documents"], both["answer"]
    solvable, undecided = truth != "D", answer == "D"
    both["outcome"] = "wrong"
    both.loc[~solvable & ~undecided, "outcome"] = "invented"
    both.loc[~solvable & undecided, "outcome"] = "rightly undecided"
    both.loc[solvable & undecided, "outcome"] = "missed"
    both.loc[solvable & (answer == truth), "outcome"] = "solved"
    both.loc[answer.isna(), "outcome"] = "no answer"
    columns = ["case_id", "field", "draft_with_documents", "answer", "outcome"]
    return both[columns]


if __name__ == "__main__":
    print(score_rules().round(2).to_string())
    print(score_conflict_rules().to_string())
