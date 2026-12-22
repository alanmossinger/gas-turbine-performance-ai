"""Tests for gtperf.agent.review_queue."""

import json
from functools import partial

import pytest

from gtperf.agent import conflict_tools, review_queue
from gtperf.agent.conflict_tools import call_tool, load_run
from gtperf.agent.review_queue import load_queue, numbers_in, propose_change

QUOTE = {"document": "plan_a", "page": 2, "quote": "ST1 CA  100,000"}
GOOD = {
    "field": "capacity",
    "answer": "A",
    "reason": "117.6 MVA is 100 MW, as on page 2 of plan_a.",
    "calculations": ["117.6 * 0.85 = 100.0"],
    "quotes": [QUOTE],
}


@pytest.fixture(autouse=True)
def one_run(monkeypatch, tmp_path):
    """Run r1 read one case and one page; run r0 saw another number, 555."""
    page = {"document": "plan_a", "page": 2, "text": "Unit kW\nST1 CA 100,000"}
    calls = [
        {"run_id": "r0", "inputs": {}, "result": {"epa_mw": 555.0}},
        {"run_id": "r1", "inputs": {}, "result": {"epa_mw": 117.6, "pf": 0.85}},
        {"run_id": "r1", "inputs": {}, "result": [{"nameplate_mw": 100.0}]},
        {"run_id": "r1", "inputs": {"words": "777"}, "result": {"pages": []}},
        {"run_id": "r1", "inputs": {}, "result": page},
        {"run_id": "r1", "inputs": {}, "error": "No page 888."},
    ]
    log = tmp_path / "log.jsonl"
    log.write_text("\n".join(map(json.dumps, calls)), encoding="utf-8")
    monkeypatch.setattr(review_queue, "load_run", lambda run: load_run(run, log))
    monkeypatch.setattr(review_queue, "open_fields", lambda case_id: ["capacity"])
    monkeypatch.setattr(review_queue, "QUEUE_PATH", tmp_path / "queue.parquet")


def test_a_supported_proposal_waits_for_review():
    propose_change("r1", "1-ST1", **GOOD)
    row = load_queue().iloc[0]
    assert (row["case_id"], row["answer"]) == ("1-ST1", "A")
    assert row["status"] == "waiting for review"
    assert row["quotes"] == "plan_a page 2: ST1 CA  100,000"


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"field": "start_year"}, "not open"),
        ({"answer": "E"}, "one of"),
        ({"reason": " "}, "Give a reason"),
        ({"reason": "The nameplate is 101 MW."}, "101"),
        ({"reason": "Another run saw 555 MW."}, "555"),
        ({"reason": "I searched for 777 MW."}, "777"),
        ({"reason": "The error named 888."}, "888"),
        ({"calculations": ["117.6 * 0.85 = 99.0"]}, "is wrong"),
        ({"calculations": ["117.6 * 0.90 = 105.8"]}, "0.9"),
        ({"calculations": ["about 100"]}, "like this"),
        ({"quotes": [QUOTE | {"quote": "ST1 CA 200,000"}]}, "not returned"),
        ({"quotes": [QUOTE | {"page": 3}]}, "not returned"),
        ({"quotes": [QUOTE | {"quote": ""}]}, "not returned"),
    ],
)
def test_an_unsupported_proposal_is_refused_and_not_saved(change, message):
    with pytest.raises(ValueError, match=message):
        propose_change("r1", "1-ST1", **GOOD | change)
    assert load_queue().empty


def test_cannot_decide_needs_no_calculation_or_quote():
    unsure = {"answer": "D", "reason": "Not settled.", "calculations": [], "quotes": []}
    propose_change("r1", "1-ST1", **GOOD | unsure)
    assert load_queue()["answer"].tolist() == ["D"]


def test_one_answer_per_run_and_a_new_run_replaces_the_waiting_one():
    propose_change("r0", "1-ST1", "capacity", "D", "Not settled.", [], [])
    propose_change("r1", "1-ST1", **GOOD)
    with pytest.raises(ValueError, match="already proposed"):
        propose_change("r1", "1-ST1", **GOOD)
    assert load_queue()["status"].tolist() == ["replaced", "waiting for review"]


def test_claude_cannot_choose_another_case_or_run(tmp_path):
    tools = {"propose_change": partial(propose_change, "r1", "1-ST1")}
    for extra in ({"case_id": "2-GT1"}, {"run_id": "r0"}):
        log = tmp_path / "new.jsonl"
        answer = call_tool("propose_change", GOOD | extra, log, "r1", tools)
        assert "error" in answer
    assert load_queue().empty


def test_the_read_only_tools_cannot_write_a_proposal():
    assert "propose_change" not in conflict_tools.TOOLS


def test_digits_inside_a_name_are_not_numbers():
    assert numbers_in("CT3A is 69,900 kW, or 69.9 MW") == {69900.0, 69.9}
