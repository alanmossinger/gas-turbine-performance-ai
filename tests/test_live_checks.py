"""Tests for the live checks, with a stand-in that undoes a request like Salesforce."""

import pandas as pd
import pytest
import test_requirements_sync as requirements
from test_crm import GOLDEN

from gtperf.integration import live_checks
from gtperf.integration.live_checks import (
    ACCEPTED,
    add_demo,
    bad_records,
    chain,
    check_access,
    check_correction,
    check_rules,
    save_rows,
    try_and_undo,
)
from gtperf.simulators import erp

HALTED = [{"errorCode": "PROCESSING_HALTED", "message": "undone"}]


class FakeAssets:
    """One asset whose capacity can be read and changed."""

    capacity = 100.0

    def update(self, record_id: str, fields: dict) -> int:
        """Change the capacity."""
        self.capacity = fields["Capacity_MW__c"]
        return 204


class FakeOrg:
    """Refuses the steps named in refuse, and an account without a name."""

    sf_version = "59.0"

    def __init__(self, refuse: str = "", undo: bool = True):
        self.refuse, self.undo, self.there = refuse, undo, 0
        self.sent, self.Asset = [], FakeAssets()

    def query(self, text: str) -> dict:
        """The count of demo customers, or one record."""
        record = {"Id": "001", "Capacity_MW__c": self.Asset.capacity}
        return {"totalSize": self.there, "records": [record]}

    def restful(self, path: str, method: str, json: dict) -> dict:
        """All steps count, or none, as in a composite request."""
        assert json["allOrNone"] is True
        steps = json["compositeRequest"]
        self.sent.append(steps)
        assert json["collateSubrequests"] is False  # the order must be kept
        failed = set()
        for step in steps:
            no_name = step["referenceId"] == "undo" and "Name" not in step["body"]
            if step["referenceId"] == self.refuse or (no_name and not failed):
                failed.add(step["referenceId"])
        answers = []
        for step in steps:
            name = step["referenceId"]
            code, body = 201, {"id": "1", "success": True}
            if failed and self.undo:
                code, body = 400, HALTED
            if name in failed:
                error = "REQUIRED_FIELD_MISSING" if name == "undo" else "RULE"
                code, body = 400, [{"errorCode": error, "message": f"{name} refused"}]
            answers.append({"referenceId": name, "httpStatusCode": code, "body": body})
        return {"compositeResponse": answers}


def test_the_demo_chain_is_invented_linked_and_added_once():
    names = [fields["Name"] for _, _, fields in chain()]
    assert all(name.startswith("DEMO-") for name in names)
    org = FakeOrg()
    assert add_demo(org) == "created 4 records"
    org.there = 1
    assert add_demo(org) == "already there"
    assert len(org.sent) == 1


def test_half_a_demo_chain_is_an_error():
    with pytest.raises(RuntimeError, match="Nothing was added"):
        add_demo(FakeOrg(refuse="project"))


def test_every_try_ends_with_a_step_that_undoes_it():
    org = FakeOrg()
    rows = check_rules(org)
    for steps in org.sent:
        assert steps[-1]["referenceId"] == "undo"
        assert steps[-1]["body"]["Description"] == "@{tested.id}"  # never too early
    # An org without rules accepts everything, so only the correct records pass.
    passed = {line["case"] for line in rows if line["passed"]}
    assert passed == {c for c, expected, _ in bad_records("1") if expected == ACCEPTED}
    assert len(passed) == 5


def test_a_record_that_stays_or_a_wrong_failure_stops_the_check():
    step = {"method": "PATCH", "url": "/x", "referenceId": "tested", "body": {"a": 1}}
    with pytest.raises(RuntimeError, match="was kept"):
        try_and_undo(FakeOrg(undo=False), [step], "tested")
    with pytest.raises(RuntimeError, match="Another step"):
        try_and_undo(FakeOrg(refuse="other"), [step | {"referenceId": "other"}], "x")
    assert "refused" in try_and_undo(FakeOrg(refuse="tested"), [step], "tested")


@pytest.mark.parametrize("overwrites", [False, True])
def test_the_correction_check_notices_an_overwrite(monkeypatch, overwrites):
    org = FakeOrg()

    def load(crm, name, records):
        if overwrites:
            crm.Asset.capacity = 100.0
        return pd.DataFrame({"result": ["already there"] * len(records)})

    monkeypatch.setattr(live_checks, "add_missing", load)
    rows = check_correction(org, GOLDEN)
    assert [line["passed"] for line in rows] == [True, True, not overwrites, True]
    assert org.Asset.capacity == 100.0  # put back


def test_a_failed_load_still_puts_the_value_back(monkeypatch):
    org = FakeOrg()

    def broken(*_):
        raise ConnectionError

    monkeypatch.setattr(live_checks, "add_missing", broken)
    with pytest.raises(ConnectionError):
        check_correction(org, GOLDEN)
    assert org.Asset.capacity == 100.0


def test_an_administrator_fails_the_access_check():
    assert [line["passed"] for line in check_access(FakeOrg())] == [False, False]


def test_a_new_result_replaces_only_its_own_check(tmp_path, monkeypatch):
    monkeypatch.setattr(live_checks, "RESULT_PATH", tmp_path / "checks.csv")
    save_rows([live_checks.row("rule", "a", "x", "x")])
    save_rows([live_checks.row("access", "b", "x", "y")])
    table = save_rows([live_checks.row("rule", "c", "x", "x")])
    assert table["case"].tolist() == ["b", "c"]
    assert table["passed"].tolist() == [False, True]


class MessageOrg(requirements.FakeOrg):
    """Also tells when each requirement was last changed: here, after each write."""

    sf_version = "59.0"

    def query(self, text: str) -> dict:
        """The state of all records, or one link or requirement by its key."""
        if "Key__c = " in text:
            return super().query(text)
        table = self.Project_Requirement__c
        return {"records": [{"Id": "1", "SystemModstamp": table.writes}]}


@pytest.mark.parametrize("lost", [False, True])
def test_old_and_wrong_messages_change_nothing(monkeypatch, tmp_path, lost):
    monkeypatch.setattr(erp, "ERP_PATH", tmp_path / "erp.db")
    refused = "CANNOT_INSERT_UPDATE_ACTIVATE_ENTITY: not allowed"
    monkeypatch.setattr(live_checks, "try_and_undo", lambda *_: refused)
    org = MessageOrg()
    erp.start_orders()
    with pytest.raises(RuntimeError, match="Move a part"):
        live_checks.check_messages(org)
    erp.change_line("PO-1001", 10, expected="2027-06-21")
    for message in erp.read_outbox():
        live_checks.apply_message(org, message)
    if lost:  # Salesforce no longer has one part, so sending it again adds it
        del org.Project_Requirement__c.rows["DEMO ERP|PO-1001-20"]
    rows = live_checks.check_messages(org)
    assert [line["passed"] for line in rows] == [not lost, True, True, True, True]
    assert ("CHANGED" in rows[0]["result"]) is lost
