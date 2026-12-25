"""Tests for the conflict figure and the shared figure style."""

import matplotlib
import pandas as pd

from gtperf import plots
from gtperf.conflict_figure import count_results, draw_results
from gtperf.decisions import COLUMNS

matplotlib.use("Agg")  # draw without opening a window

CASES = pd.DataFrame(
    {
        "case_id": ["1-ST1", "2-GT1", "3-GT1"],
        "issue": ["capacity + start_year", "capacity", "capacity"],
    }
)


def decision(case_id: str, field: str, run_id: str, **changes: str) -> dict:
    """One line of the decision log; an approval unless changed."""
    row = dict.fromkeys(COLUMNS, "") | {"decision": "approved", "answer": "D"}
    return row | {"case_id": case_id, "field": field, "run_id": run_id} | changes


LOG = pd.DataFrame(
    [
        decision("1-ST1", "capacity", "rule 1-ST1", answer="A"),
        decision("1-ST1", "start_year", "1-ST1 t", decision="rejected", answer="A"),
        decision(
            "1-ST1",
            "start_year",
            "1-ST1 t",
            decision="rejected",
            answer="A",
            corrected_answer="C",
        ),
        decision("2-GT1", "capacity", "2-GT1 t"),
    ]
)


def test_every_conflict_is_counted_once_under_who_gave_the_answer():
    counts = count_results(CASES, LOG)
    assert counts.to_numpy().sum() == 4
    assert counts.loc["EIA value kept", "Rule"] == 1
    assert counts.loc["Both are right", "Person, as a correction"] == 1
    assert counts.loc["Cannot decide yet", "Agent"] == 1
    assert counts.loc["No answer yet", "Nobody yet"] == 1


def test_the_title_states_the_finding():
    fig = draw_results(count_results(CASES, LOG))
    title = fig.texts[0].get_text()
    assert title.startswith("2 of 4 conflicts are settled, 1 need more evidence")


def test_a_figure_is_saved_as_png(monkeypatch, tmp_path):
    monkeypatch.setattr(plots, "FIGURES_DIR", tmp_path / "figures")
    fig, _ = plots.new_figure("Finding", "Data")
    path = plots.save_figure(fig, "example")
    assert path.name == "example.png"
    assert path.read_bytes().startswith(b"\x89PNG")
