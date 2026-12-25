"""Tests for gtperf.agent.evaluate, with no request to Claude."""

import pandas as pd

from gtperf.agent import evaluate
from gtperf.agent.evaluate import cases_to_run, run_cases, save_runs


def fake_investigate(cost: float):
    """An investigation that only reports its cost."""
    return lambda case_id, client: {"run_id": case_id, "cost_usd": cost, "answers": {}}


def test_every_case_runs_once_while_there_is_money(monkeypatch):
    monkeypatch.setattr(evaluate, "investigate", fake_investigate(0.1))
    runs = run_cases(["1-1", "1-2", "1-3", "1-4", "1-5"], None)
    assert sorted(run["run_id"] for run in runs) == ["1-1", "1-2", "1-3", "1-4", "1-5"]


def test_no_new_case_starts_above_the_money_limit(monkeypatch):
    monkeypatch.setattr(evaluate, "WORKERS", 1)
    monkeypatch.setattr(evaluate, "investigate", fake_investigate(0.7))
    assert len(run_cases(["1-1", "1-2", "1-3", "1-4"], None)) == 2


def test_a_second_session_keeps_the_first_runs(monkeypatch, tmp_path):
    monkeypatch.setattr(evaluate, "RUNS_PATH", tmp_path / "agent" / "runs.parquet")
    save_runs([{"run_id": "a", "cost_usd": 0.1, "answers": {}}])
    save_runs([{"run_id": "b", "cost_usd": 0.2, "answers": {}}])
    table = pd.read_parquet(evaluate.RUNS_PATH)
    assert table["run_id"].tolist() == ["a", "b"]


def test_answered_cases_run_again_only_when_asked():
    rows = [("1-1", "solved"), ("1-2", "no answer"), ("1-2", "no answer")]
    compared = pd.DataFrame(rows, columns=["case_id", "outcome"])
    assert cases_to_run(compared, again=False) == ["1-2"]
    assert cases_to_run(compared, again=True) == ["1-1", "1-2"]
