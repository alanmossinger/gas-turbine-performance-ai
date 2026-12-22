"""Score customer matches. The only module that reads the answer key."""

import pandas as pd

from gtperf.config import INTERIM_DIR
from gtperf.matching import RULES, load_systems, match_records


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


if __name__ == "__main__":
    print(score_rules().round(2).to_string())
