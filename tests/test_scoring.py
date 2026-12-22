"""Tests for gtperf.scoring."""

import pandas as pd
import pytest

from gtperf.scoring import compare_agent, score_answers, score_matches

TRUE_ID = pd.Series(
    {"CRM-1": "A", "CRM-2": "B", "ERP-1": "A", "ERP-2": "B", "ERP-3": "B", "ERP-4": "C"}
)
CRM = pd.DataFrame({"source_id": ["CRM-1", "CRM-2"]})  # customer C is not in the CRM


def score(crm_ids: list[str | None]) -> dict:
    """Score one answer for each of the four ERP records."""
    records = ["ERP-1", "ERP-2", "ERP-3", "ERP-4"]
    result = pd.DataFrame({"source_id": records, "crm_id": crm_ids})
    return score_matches(result, CRM, TRUE_ID)


def test_perfect_answer_leaves_the_missing_customer_unmatched():
    result = score(["CRM-1", "CRM-2", "CRM-2", None])
    assert (result["precision"], result["recall"]) == (1, 1)
    assert result["false_merge_rate"] == 0


def test_wrong_and_missed_matches_are_counted_apart():
    result = score(["CRM-1", "CRM-1", None, "CRM-2"])
    assert (result["right"], result["wrong"], result["missed"]) == (1, 2, 1)
    assert result["precision"] == pytest.approx(1 / 3)
    assert result["recall"] == pytest.approx(1 / 3)
    assert result["false_merge_rate"] == pytest.approx(2 / 4)


def test_no_matches_has_no_precision():
    result = score([None, None, None, None])
    assert pd.isna(result["precision"])
    assert result["recall"] == 0


def test_wrong_answers_and_missing_answers_are_counted_apart():
    labels = pd.DataFrame(
        {"case_id": ["1-1", "1-2", "1-3", "1-4"], "field": "capacity"}
    ).assign(truth=["A", "C", "A", "D"])
    answers = labels[["case_id", "field"]].assign(answer=["A", "A", "D", "D"])
    score = score_answers(answers, labels, "truth")
    assert score == {"labels": 4, "right": 2, "wrong": 1, "undecided_but_solvable": 1}


def test_an_invented_answer_is_not_counted_as_an_ordinary_mistake():
    cases = ["1-1", "1-2", "1-3", "1-4", "1-5", "1-6"]
    labels = pd.DataFrame({"case_id": cases, "field": "capacity"})
    labels["draft_with_documents"] = ["A", "A", "A", "D", "D", "D"]
    queue = labels[["case_id", "field"]].assign(
        answer=["A", "D", "C", "D", "A", "D"],
        status=["approved", *["waiting for review"] * 4, "replaced"],
    )
    assert compare_agent(labels, queue)["outcome"].tolist() == [
        "solved",
        "missed",
        "wrong",
        "rightly undecided",
        "invented",
        "no answer",
    ]
