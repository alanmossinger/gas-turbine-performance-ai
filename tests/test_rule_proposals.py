"""Tests for gtperf.rule_proposals."""

import pandas as pd
import pytest

from gtperf import decisions
from gtperf.agent import review_queue
from gtperf.agent.review_queue import check_calculation, load_queue
from gtperf.decisions import decide, load_decisions
from gtperf.rule_proposals import propose_rule_answers

CASE = {
    "issue": "capacity",
    "prime_mover": "CA",
    "epa_mw": 268.4,
    "nameplate_mw": 228.1,
    "power_factor": 0.85,
    "epa_start_year": 2001,
    "eia_operating_year": 2005,
    "gas_turbine_year_gap": 0,
}
CASES = pd.DataFrame(
    [
        CASE | {"case_id": "1-ST1", "issue": "capacity + start_year"},
        CASE | {"case_id": "1-ST2"},
        CASE | {"case_id": "1-ST3", "epa_mw": 200.0},  # no rule explains this one
    ]
)


@pytest.fixture(autouse=True)
def empty_queue(monkeypatch, tmp_path):
    """Write to a temporary queue and log."""
    monkeypatch.setattr(review_queue, "QUEUE_PATH", tmp_path / "queue.parquet")
    monkeypatch.setattr(decisions, "DECISIONS_PATH", tmp_path / "log.parquet")


def test_only_the_answers_of_a_rule_are_proposed():
    assert propose_rule_answers(CASES) == 3
    queue = load_queue()
    assert queue[["run_id", "field", "answer"]].values.tolist() == [
        ["rule 1-ST1", "capacity", "A"],
        ["rule 1-ST1", "start_year", "C"],
        ["rule 1-ST2", "capacity", "A"],
    ]
    assert set(queue["status"]) == {"waiting for review"}


def test_the_calculation_is_right_and_the_years_are_named():
    propose_rule_answers(CASES)
    capacity, years = load_queue().head(2).itertuples()
    assert check_calculation(capacity.calculations, {268.4, 0.85}) == 228.1
    assert "2001" in years.reason and "2005" in years.reason


def test_a_near_match_shows_the_difference():
    near = CASES.iloc[[1]].assign(epa_mw=115.0, nameplate_mw=98.2)
    propose_rule_answers(pd.concat([CASES.iloc[[0]], near]))
    exact, _, close = load_queue()["reason"]
    assert "equals EIA's nameplate" in exact
    assert "is within 0.5% of EIA's nameplate" in close


def test_a_second_run_adds_nothing_even_after_a_decision():
    propose_rule_answers(CASES)
    decide("rule 1-ST2", "capacity", "rejected", "Reviewer", "Not convinced.")
    assert propose_rule_answers(CASES) == 0
    assert load_decisions()["case_id"].tolist() == ["1-ST2"]
    assert (load_queue()["status"] == "waiting for review").sum() == 2
