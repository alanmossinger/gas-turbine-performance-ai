"""Tests for gtperf.review_page, with no browser and no real data."""

from pathlib import Path

import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

from gtperf import decisions, golden_record, review_page
from gtperf.agent import conflict_tools, review_queue
from gtperf.decisions import load_decisions
from gtperf.review_page import plain, proposed_by

PAGE = str(Path(review_page.__file__))


@pytest.fixture
def page(monkeypatch, tmp_path):
    """The page with one waiting proposal, whose reason tries to add an image."""
    monkeypatch.setattr(review_queue, "QUEUE_PATH", tmp_path / "queue.parquet")
    monkeypatch.setattr(decisions, "DECISIONS_PATH", tmp_path / "log.parquet")
    case = {
        "case_id": "1-ST1",
        "plant_name": "Plant One",
        "eia_generator_id": "ST1",
        "prime_mover": "steam turbine",
        "epa_mw": 120.0,
        "nameplate_mw": 100.0,
    }
    monkeypatch.setattr(conflict_tools, "get_case", lambda case_id: case)
    monkeypatch.setattr(conflict_tools, "load_run", lambda run_id: [])
    monkeypatch.setattr(golden_record, "update_golden_record", pd.DataFrame)
    row = {
        "run_id": "r1",
        "time": "",
        "case_id": "1-ST1",
        "field": "capacity",
        "answer": "D",
        "reason": "See ![x](http://bad.example/x.png)",
        "calculations": "",
        "quotes": "lakeland_2024 page 13: nominal 120 MW",
        "status": "waiting for review",
    }
    review_queue.save_queue(pd.DataFrame([row]))
    return AppTest.from_file(PAGE, default_timeout=30).run()


def test_the_page_shows_the_evidence_and_a_link_to_the_page(page):
    assert not page.exception
    assert [metric.value for metric in page.main.metric] == [
        "120.0 MW",
        "100.0 MW",
        "Cannot decide",
    ]
    links = [text.value for text in page.markdown if "Lakeland" in text.value]
    assert links[0].endswith("Lakeland%20Electric.pdf#page=13)")


def test_text_from_the_agent_cannot_add_an_image(page):
    assert not any("![x](" in text.value for text in page.markdown)
    assert plain("[a](b)") == r"\[a\]\(b\)"


def test_the_page_says_who_proposed_the_answer(page):
    assert "proposed by the agent" in page.main.caption[1].value
    assert proposed_by("rule 1-ST1") == "rule"


def test_no_name_means_no_decision(page):
    page.main.button[0].click().run()
    assert page.error[0].value == "Enter your name first."
    assert load_decisions().empty


def test_approve_records_the_name_and_empties_the_list(page):
    page.sidebar.text_input[0].set_value("Reviewer").run()
    page.main.button[0].click().run()
    assert not page.exception
    assert load_decisions()[["reviewer", "decision"]].values.tolist() == [
        ["Reviewer", "approved"]
    ]
    assert page.success[0].value == "Nothing is waiting for review."


def test_a_rejected_proposal_stays_until_it_has_an_answer(page):
    page.sidebar.text_input[0].set_value("Reviewer").run()
    page.main.text_input[0].set_value("Wrong.").run()
    page.main.button[1].click().run()
    assert page.info[0].value.startswith("You rejected this proposal.")
    assert [button.disabled for button in page.main.button] == [True, True]
    page.main.selectbox[1].select("C").run()
    page.main.text_input[0].set_value("Both are right.").run()
    page.main.button[1].click().run()
    assert not page.exception
    assert load_decisions()["corrected_answer"].tolist() == ["", "C"]
    assert page.success[0].value == "Nothing is waiting for review."
    rejected = [m.value for m in page.sidebar.metric if m.label.startswith("Rejected")]
    assert rejected == ["1", "0"]
