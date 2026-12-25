"""Tests for the decision log and the golden record: nothing changes unapproved."""

from pathlib import Path

import pandas as pd
import pytest

from gtperf import agent, decisions
from gtperf.agent import review_queue
from gtperf.agent.review_queue import load_queue, save_queue
from gtperf.decisions import (
    COLUMNS,
    decide,
    load_decisions,
    publish_decisions,
    rejected_without_answer,
    restore_decisions,
    save_decisions,
)
from gtperf.golden_record import build_golden_record

GENERATORS = pd.DataFrame(
    {
        "eia_plant_id": [1, 1, 2],
        "eia_generator_id": ["ST1", "GT1", "GT1"],
        "plant_name": ["One", "One", "Two"],
        "operator_id": ["10", "10", "20"],
        "operator": ["Operator A", "Operator A", "Operator B"],
        "nameplate_mw": [100.0, 50.0, 70.0],
        "epa_mw": [120.0, 50.0, 60.0],
        "eia_operating_year": [2002, 2001, 1990],
        "epa_start_year": [1999, 2001, 1990],
    }
)
CASES = pd.DataFrame(
    {"case_id": ["1-ST1", "2-GT1"], "issue": ["capacity + start_year", "capacity"]}
)


@pytest.fixture(autouse=True)
def one_proposal(monkeypatch, tmp_path):
    """One proposal waits: use EPA's capacity for generator 1-ST1."""
    monkeypatch.setattr(review_queue, "QUEUE_PATH", tmp_path / "queue.parquet")
    monkeypatch.setattr(decisions, "DECISIONS_PATH", tmp_path / "log.parquet")
    row = dict.fromkeys(review_queue.COLUMNS, "") | {
        "run_id": "r1",
        "case_id": "1-ST1",
        "field": "capacity",
        "answer": "B",
        "status": "waiting for review",
    }
    save_queue(pd.DataFrame([row]))


def golden() -> pd.DataFrame:
    """The golden record after every decision so far."""
    record = build_golden_record(GENERATORS, CASES, load_decisions())
    return record.set_index("generator_key")


def test_a_waiting_or_rejected_proposal_changes_nothing():
    before = golden()
    assert before["capacity_mw"].tolist() == [100, 50, 70]
    assert before["capacity_status"].tolist() == [
        "in conflict",
        "no conflict",
        "in conflict",
    ]
    decide("r1", "capacity", "rejected", "Reviewer", "No source for 120.")
    pd.testing.assert_frame_equal(golden(), before)


def test_an_approval_changes_only_that_field():
    before = golden()
    decide("r1", "capacity", "approved", "Reviewer", "")
    after = golden()
    assert after.loc["1-ST1", "capacity_mw"] == 120
    assert after.loc["1-ST1", "capacity_status"] == "EPA value used"
    changed = ["capacity_mw", "capacity_status"]
    pd.testing.assert_frame_equal(
        after.drop(columns=changed), before.drop(columns=changed)
    )
    pd.testing.assert_frame_equal(after.drop("1-ST1"), before.drop("1-ST1"))


@pytest.mark.parametrize(
    ("answer", "status"),
    [("A", "EIA value kept"), ("C", "both right"), ("D", "undecided")],
)
def test_only_answer_b_changes_the_value(answer, status):
    save_queue(load_queue().assign(answer=answer))
    decide("r1", "capacity", "approved", "Reviewer", "")
    row = golden().loc["1-ST1"]
    assert (row["capacity_mw"], row["capacity_status"]) == (100, status)


def test_the_latest_approval_wins():
    decide("r1", "capacity", "approved", "Reviewer", "")
    newer = load_queue().assign(run_id="r2", answer="A", status="waiting for review")
    save_queue(pd.concat([load_queue(), newer], ignore_index=True))
    decide("r2", "capacity", "approved", "Reviewer", "")
    assert golden().loc["1-ST1", "capacity_mw"] == 100
    assert len(load_decisions()) == 2


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"decision": "maybe"}, "approved or rejected"),
        ({"reviewer": " "}, "name"),
        ({"decision": "rejected"}, "why"),
        ({"run_id": "r9"}, "no longer waiting"),
        ({"field": "start_year"}, "no longer waiting"),
    ],
)
def test_an_incomplete_decision_is_not_recorded(change, message):
    good = {"decision": "approved", "reviewer": "Reviewer", "note": ""}
    with pytest.raises(ValueError, match=message):
        decide(**{"run_id": "r1", "field": "capacity"} | good | change)
    assert load_decisions().empty
    assert load_queue()["status"].tolist() == ["waiting for review"]


def test_a_proposal_is_decided_only_once():
    decide("r1", "capacity", "approved", "Reviewer", "")
    with pytest.raises(ValueError, match="no longer waiting"):
        decide("r1", "capacity", "rejected", "Reviewer", "Changed my mind.")
    assert load_decisions()["reviewer"].tolist() == ["Reviewer"]


@pytest.mark.parametrize(
    ("corrected", "value", "status"),
    [
        ("A", 100, "EIA value kept"),
        ("C", 100, "both right"),
        ("D", 100, "undecided"),
    ],
)
def test_a_rejection_can_carry_the_right_answer(corrected, value, status):
    decide("r1", "capacity", "rejected", "Reviewer", "Wrong.", corrected)
    row = golden().loc["1-ST1"]
    assert (row["capacity_mw"], row["capacity_status"]) == (value, status)
    log = load_decisions()
    assert log[["decision", "answer", "corrected_answer"]].values.tolist() == [
        ["rejected", "B", corrected]
    ]


def test_a_correction_to_b_uses_the_epa_value():
    save_queue(load_queue().assign(answer="A"))
    decide("r1", "capacity", "rejected", "Reviewer", "EPA is right.", "B")
    assert golden().loc["1-ST1", "capacity_mw"] == 120


def test_the_right_answer_can_be_added_once_after_a_rejection():
    decide("r1", "capacity", "rejected", "Reviewer", "Wrong.")
    assert len(rejected_without_answer(load_queue(), load_decisions())) == 1
    decide("r1", "capacity", "rejected", "Reviewer", "Both are right.", "C")
    assert golden().loc["1-ST1", "capacity_status"] == "both right"
    assert load_decisions()["corrected_answer"].tolist() == ["", "C"]
    assert rejected_without_answer(load_queue(), load_decisions()).empty
    with pytest.raises(ValueError, match="no longer waiting"):
        decide("r1", "capacity", "rejected", "Reviewer", "Again.", "A")


def test_a_newer_proposal_replaces_the_need_for_an_answer():
    decide("r1", "capacity", "rejected", "Reviewer", "Wrong.")
    newer = load_queue().assign(run_id="r2", status="waiting for review")
    save_queue(pd.concat([load_queue(), newer], ignore_index=True))
    assert rejected_without_answer(load_queue(), load_decisions()).empty


@pytest.mark.parametrize(
    ("decision", "corrected", "message"),
    [
        ("approved", "A", "clear the corrected"),
        ("rejected", "X", "A, B, C or D"),
        ("rejected", "B", "Approve it instead"),
    ],
)
def test_a_wrong_correction_is_not_recorded(decision, corrected, message):
    with pytest.raises(ValueError, match=message):
        decide("r1", "capacity", decision, "Reviewer", "Why.", corrected)
    assert load_decisions().empty
    assert load_queue()["status"].tolist() == ["waiting for review"]


def test_a_log_from_before_corrections_still_works():
    decide("r1", "capacity", "approved", "Reviewer", "")
    save_decisions(load_decisions().drop(columns="corrected_answer"))
    assert list(load_decisions().columns) == COLUMNS
    assert golden().loc["1-ST1", "capacity_mw"] == 120


def test_no_agent_module_can_approve_or_write_the_golden_record():
    for path in Path(agent.__file__).parent.glob("*.py"):
        code = path.read_text(encoding="utf-8")
        assert "gtperf.decisions" not in code
        assert "gtperf.golden_record" not in code
        assert "gtperf.integration" not in code


def test_an_earlier_decision_does_not_settle_a_value_that_is_missing():
    decide("r1", "capacity", "approved", "Reviewer", "")
    broken = GENERATORS.assign(epa_mw=[None, 50.0, 60.0])
    record = build_golden_record(broken, CASES, load_decisions())
    assert record["capacity_status"].tolist() == [
        "value not usable",
        "no conflict",
        "in conflict",
    ]


def test_a_generator_that_appears_twice_stops_the_golden_record():
    twice = pd.concat([GENERATORS, GENERATORS.head(1)], ignore_index=True)
    with pytest.raises(ValueError, match="twice"):
        build_golden_record(twice, CASES, load_decisions())


def test_a_fresh_copy_gets_the_same_decisions_and_never_loses_its_own(
    monkeypatch, tmp_path
):
    monkeypatch.setattr(decisions, "PUBLISHED_PATH", tmp_path / "log.csv")
    decide("r1", "capacity", "rejected", "Reviewer", "Wrong, see page 3", "C")
    before = load_decisions()
    publish_decisions()
    with pytest.raises(FileExistsError):
        restore_decisions()
    decisions.DECISIONS_PATH.unlink()
    assert restore_decisions() == 1
    pd.testing.assert_frame_equal(load_decisions(), before, check_dtype=False)
