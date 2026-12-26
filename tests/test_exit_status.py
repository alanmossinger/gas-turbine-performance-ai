"""A command that did not succeed must end with an error, so that a script notices."""

import pandas as pd
import pytest
from test_crm import GOLDEN, FakeSalesforce

from gtperf.integration import (
    crm,
    crm_check,
    live_checks,
    migrate,
    requirements_sync,
    setup_crm,
)
from gtperf.integration.requirements_sync import APPLIED, ASIDE, IGNORED, WAITING


def ends_well(command, *words) -> bool:
    """Run a command. An exit with a message gives status 1."""
    try:
        command(*words)
    except SystemExit as end:
        assert end.code not in (None, 0)
        return False
    return True


@pytest.fixture(autouse=True)
def no_salesforce(monkeypatch, tmp_path):
    """No connection, and no result file of the project is touched."""
    for module in (crm, crm_check, live_checks, migrate, requirements_sync, setup_crm):
        monkeypatch.setattr(module, "start_crm", FakeSalesforce)
    for module in (live_checks, requirements_sync, setup_crm):
        monkeypatch.setattr(module, "stop_in_production", lambda org: None)
    for module in (live_checks, crm_check):
        monkeypatch.setattr(module, "RESULT_PATH", tmp_path / "result.csv")


@pytest.mark.parametrize(
    ("results", "good"),
    [(["x", "x"], True), (["x", "other"], False), (["other", "other"], False)],
)
def test_live_checks(monkeypatch, capsys, results, good):
    rows = [live_checks.row("rule", "a", "x", result) for result in results]
    monkeypatch.setattr(live_checks, "check_rules", lambda org: rows)
    assert ends_well(live_checks.main, ["rules"]) is good
    assert ("FAILED" in capsys.readouterr().out) is not good
    assert live_checks.RESULT_PATH.exists()  # a failure is recorded too


@pytest.mark.parametrize(
    ("words", "states", "good"),
    [
        ([], ["Succeeded"], True),
        ([], ["Failed"], False),
        (["deploy"], ["Failed"], False),
        (["deploy"], ["Succeeded", "Failed"], False),
        (["deploy"], ["Succeeded", "Succeeded"], True),
    ],
)
def test_setup(monkeypatch, words, states, good):
    left = list(states)
    monkeypatch.setattr(
        setup_crm, "send_setup", lambda org, save: {"state": left.pop(0)}
    )
    monkeypatch.setattr(setup_crm, "describe", lambda status: status["state"])
    assert ends_well(setup_crm.main, words) is good
    assert left == []  # saving is never tried after a failed test


@pytest.mark.parametrize("kind", ["", "missing", "extra", "repeated"])
def test_compare(monkeypatch, tmp_path, kind):
    GOLDEN.to_parquet(tmp_path / "golden_record.parquet")
    monkeypatch.setattr(crm_check, "INTERIM_DIR", tmp_path)
    monkeypatch.setattr(crm_check, "read_only", lambda org: org)
    monkeypatch.setattr(crm_check, "check_setup", lambda org: None)
    monkeypatch.setattr(crm_check, "read_records", lambda org, name: None)
    counts = dict.fromkeys(["missing", "extra", "repeated", "different values"], 0)
    counts |= {kind: 1} if kind else {}
    monkeypatch.setattr(crm_check, "compare", lambda expected, found: counts)
    assert ends_well(crm_check.main) is not bool(kind)


@pytest.mark.parametrize("result", ["created", "failed"])
def test_load_and_migration(monkeypatch, result):
    line = {"object": "Asset", "key": "1", "result": result, "reason": ""}
    table = pd.DataFrame([line])
    monkeypatch.setattr(crm, "update_golden_record", lambda: GOLDEN)
    monkeypatch.setattr(crm, "load_to_crm", lambda org, golden: table)
    monkeypatch.setattr(crm, "keys_in_crm", lambda org, name: set())
    good = result == "created"
    assert ends_well(crm.main, ["load"]) is good
    assert ends_well(migrate.report, table) is good


@pytest.mark.parametrize(
    ("result", "good"),
    [(APPLIED, True), (IGNORED, True), (ASIDE, False), (WAITING, False)],
)
def test_messages(monkeypatch, result, good):
    line = {"message_id": "m", "result": result, "reason": ""}
    monkeypatch.setattr(requirements_sync, "read_outbox", list)
    monkeypatch.setattr(
        requirements_sync,
        "handle_messages",
        lambda org, messages, replay: pd.DataFrame([line]),
    )
    assert ends_well(requirements_sync.main, ["send"]) is good
