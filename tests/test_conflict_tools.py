"""Tests for gtperf.agent.conflict_tools."""

import json

import pandas as pd
import pytest

from gtperf.agent import conflict_tools
from gtperf.agent.conflict_tools import EVIDENCE, call_tool


@pytest.fixture(autouse=True)
def small_tables(monkeypatch):
    """Two generators at plant 1 and one at plant 2; only 1-ST1 is a case."""
    row = dict.fromkeys(EVIDENCE, 100.0) | {"power_factor": None, "eia_block": "CC1"}
    generators = pd.DataFrame(
        [
            row | {"eia_plant_id": 1, "eia_generator_id": "ST1", "prime_mover": "CA"},
            row | {"eia_plant_id": 1, "eia_generator_id": "GT1", "prime_mover": "CT"},
            row | {"eia_plant_id": 2, "eia_generator_id": "GT1", "prime_mover": "GT"},
        ]
    )
    case = generators.head(1).assign(
        case_id="1-ST1", plant_name="Plant One", issue="capacity", epa_units="1"
    )
    monkeypatch.setattr(conflict_tools, "load_generators", lambda: generators)
    monkeypatch.setattr(conflict_tools, "load_exceptions", lambda: case)
    pages = pd.DataFrame(
        [
            ("plan_a", 1, "Plant One is in Florida.\nNothing else."),
            ("plan_a", 2, "Nameplate kW\nPlant Two GT1 5\nPLANT ONE ST1 100,000"),
            ("plan_b", 1, "Plant Two"),
        ],
        columns=["document", "page", "text"],
    )
    monkeypatch.setattr(conflict_tools, "load_pages", lambda: pages)


def test_get_case_returns_words_and_empty_values_as_none(tmp_path):
    case = call_tool("get_case", {"case_id": "1-ST1"}, tmp_path / "log.jsonl")["result"]
    assert case["prime_mover"] == "steam turbine in a combined cycle"
    assert case["power_factor"] is None


def test_plant_list_leaves_out_other_plants(tmp_path):
    inputs = {"case_id": "1-ST1"}
    answer = call_tool("list_plant_generators", inputs, tmp_path / "log.jsonl")
    assert [row["eia_generator_id"] for row in answer["result"]] == ["ST1", "GT1"]


@pytest.mark.parametrize(
    ("name", "inputs"),
    [
        ("get_case", {"case_id": "9-XX"}),
        ("list_plant_generators", {"case_id": "2-GT1"}),
        ("get_case", {"plant": 1}),
        ("get_case", None),
        ("search_documents", {"words": "  "}),
        ("read_document_page", {"document": "plan_a", "page": 9}),
        ("read_document_page", {"document": "../.env", "page": 1}),
        ("delete_case", {"case_id": "1-ST1"}),
    ],
)
def test_bad_request_returns_an_error_instead_of_crashing(name, inputs, tmp_path):
    assert list(call_tool(name, inputs, tmp_path / "log.jsonl")) == ["error"]


def test_every_call_is_logged_even_a_failed_one(tmp_path):
    log = tmp_path / "new_folder" / "log.jsonl"
    good = call_tool("get_case", {"case_id": "1-ST1"}, log)
    bad = call_tool("get_case", {"case_id": "9-XX"}, log)
    first, second = map(json.loads, log.read_text(encoding="utf-8").splitlines())
    assert first["result"] == good["result"]
    assert second["error"] == bad["error"]
    assert second["inputs"] == {"case_id": "9-XX"}


def test_the_agent_never_sees_the_labels_or_the_rules_answer(tmp_path):
    case = call_tool("get_case", {"case_id": "1-ST1"}, tmp_path / "log.jsonl")["result"]
    assert set(case) == {"case_id", "plant_name", "issue", "epa_units", *EVIDENCE}


def test_search_needs_every_word_and_shows_the_best_line_first(tmp_path):
    inputs = {"words": "plant one st1"}
    found = call_tool("search_documents", inputs, tmp_path / "log.jsonl")["result"]
    assert found["pages_found"] == 1
    assert (found["pages"][0]["document"], found["pages"][0]["page"]) == ("plan_a", 2)
    assert found["pages"][0]["lines"][0] == "PLANT ONE ST1 100,000"


def test_search_says_how_many_pages_it_left_out(tmp_path, monkeypatch):
    monkeypatch.setattr(conflict_tools, "MAX_PAGES", 1)
    inputs = {"words": "plant"}
    found = call_tool("search_documents", inputs, tmp_path / "log.jsonl")["result"]
    assert (found["pages_found"], len(found["pages"])) == (3, 1)


def test_read_returns_the_whole_page(tmp_path):
    inputs = {"document": "plan_a", "page": 1}
    page = call_tool("read_document_page", inputs, tmp_path / "log.jsonl")["result"]
    assert page["text"] == "Plant One is in Florida.\nNothing else."
