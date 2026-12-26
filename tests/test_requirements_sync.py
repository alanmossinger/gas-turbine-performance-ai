"""Tests from the simulated ERP to a stand-in for Salesforce."""

import re

import pytest
import requests
from simple_salesforce.exceptions import SalesforceError

from gtperf.integration import requirements_sync as sync
from gtperf.integration.requirements_sync import (
    APPLIED,
    ASIDE,
    IGNORED,
    WAITING,
    handle_messages,
    load_log,
    problem_in,
)
from gtperf.simulators import erp


@pytest.fixture(autouse=True)
def own_files(monkeypatch, tmp_path):
    """A new ERP and a new log for each test."""
    monkeypatch.setattr(erp, "ERP_PATH", tmp_path / "erp.db")
    monkeypatch.setattr(sync, "LOG_PATH", tmp_path / "log.parquet")
    erp.start_orders()


class FakeTable:
    """Requirements by key. Counts the writes, and can fail before or after one."""

    def __init__(self):
        self.rows, self.writes, self.before, self.after = {}, 0, [], []

    def fail(self, errors: list) -> None:
        """Raise the next planned error, if there is one."""
        if errors and (error := errors.pop(0)):
            raise error

    def create(self, fields: dict) -> None:
        """Add one requirement; its key is its record ID here."""
        self.fail(self.before)
        key = fields["Requirement_Key__c"]
        assert key not in self.rows
        self.rows[key] = {"Id": key, **fields}
        self.writes += 1
        self.fail(self.after)

    def update(self, record_id: str, fields: dict) -> None:
        """Change one requirement."""
        self.fail(self.before)
        self.rows[record_id].update(fields)
        self.writes += 1
        self.fail(self.after)


class FakeOrg:
    """Knows one project link and the requirements."""

    def __init__(self):
        self.Project_Requirement__c = FakeTable()
        self.links = {"DEMO ERP|Project|P-1001": "project 1"}

    def query(self, text: str) -> dict:
        """One link or one requirement, by its key."""
        key = re.search(r"Key__c = '([^']*)'", text)[1]
        if "FROM System_Reference__c" in text:
            found = {"Installation_Project__c": self.links.get(key)}
            return {"records": [found] if key in self.links else []}
        row = self.Project_Requirement__c.rows.get(key)
        return {"records": [dict(row)] if row else []}


@pytest.fixture
def org():
    """An empty stand-in for Salesforce."""
    return FakeOrg()


def refusal(status: int, code: str = "SOME_RULE") -> SalesforceError:
    """An error as the Salesforce client raises it."""
    return SalesforceError("url", status, "name", [{"errorCode": code}])


def run(org, **options) -> list[str]:
    """Handle the whole outbox without waiting, and return the results."""
    waits = []
    done = handle_messages(org, erp.read_outbox(), sleep=waits.append, **options)
    org.waits = waits
    return done["result"].tolist()


def test_a_new_date_reaches_salesforce_once_and_prices_never_do(org):
    assert run(org) == [APPLIED, APPLIED]
    erp.change_line("PO-1001", 10, expected="2027-06-21")
    assert run(org) == [APPLIED]
    assert run(org) == []
    table = org.Project_Requirement__c
    row = table.rows["DEMO ERP|PO-1001-10"]
    assert (row["Expected_Date__c"], row["Source_Version__c"]) == ("2027-06-21", 2)
    assert row["Installation_Project__c"] == "project 1"
    assert table.writes == 3
    sent = str(erp.read_outbox()) + str(table.rows)
    assert "Supplier" not in sent and "410000" not in sent


def test_sending_everything_again_changes_nothing(org):
    erp.change_line("PO-1001", 10, expected="2027-06-21")
    run(org)
    writes = org.Project_Requirement__c.writes
    assert set(run(org, replay=True)) == {IGNORED}
    sync.LOG_PATH.unlink()  # even without the log, Salesforce's version protects it
    assert run(org) == [ASIDE, IGNORED, IGNORED]
    assert org.Project_Requirement__c.writes == writes


def test_an_older_message_never_overwrites_a_newer_one(org):
    erp.change_line("PO-1001", 10, expected="2027-06-21")
    first, second, newer = erp.read_outbox()
    done = handle_messages(org, [newer, first, second])
    assert done["result"].tolist() == [APPLIED, ASIDE, APPLIED]
    assert "older than version 2" in done.loc[1, "reason"]
    changed = newer | {"message_id": "x", "expected_date": "2027-07-01"}
    done = handle_messages(org, [changed])
    assert done.loc[0, "reason"] == "same version, other content"


def test_an_unknown_project_is_set_aside_until_a_person_links_it(org):
    link = org.links.popitem()
    assert run(org) == [ASIDE, ASIDE]
    assert org.Project_Requirement__c.rows == {}
    org.links.update([link])
    assert run(org) == []  # set aside means that a person decides when to go on
    assert run(org, replay=True) == [APPLIED, APPLIED]


def test_a_requirement_does_not_move_to_another_project(org):
    run(org)
    org.links["DEMO ERP|Project|P-1002"] = "project 2"
    moved = erp.read_outbox()[0] | {"message_id": "m", "project_id": "P-1002"}
    done = handle_messages(org, [moved | {"version": 2}])
    assert done.loc[0, "reason"] == "the requirement belongs to another project"


@pytest.mark.parametrize(
    "error",
    [
        requests.ConnectionError(),
        requests.ReadTimeout(),
        refusal(503),
        refusal(400, "UNABLE_TO_LOCK_ROW"),
        refusal(400, "CANNOT_EXECUTE_FLOW_TRIGGER"),
    ],
)
def test_two_failures_then_success_writes_once(org, error):
    org.Project_Requirement__c.before = [error, error]
    assert run(org) == [APPLIED, APPLIED]
    assert org.waits == [1, 2]
    assert org.Project_Requirement__c.writes == 2


def test_a_lost_answer_does_not_write_twice(org):
    org.Project_Requirement__c.after = [requests.ReadTimeout()]
    assert run(org) == [IGNORED, APPLIED]
    assert org.Project_Requirement__c.writes == 2
    erp.change_line("PO-1001", 10, expected="2027-06-21")
    run(org)
    assert set(run(org, replay=True)) == {IGNORED}  # also the one with the lost answer


def test_when_salesforce_is_down_the_messages_keep_their_order(org):
    org.Project_Requirement__c.before = [requests.ConnectionError()] * 3
    assert run(org) == [WAITING]  # the second message is not tried
    assert run(org) == [APPLIED, APPLIED]
    assert load_log()["result"].tolist() == [WAITING, APPLIED, APPLIED]


def test_a_refused_message_is_set_aside_but_missing_access_stops_the_run(org):
    org.Project_Requirement__c.before = [refusal(400)]
    assert run(org) == [ASIDE, APPLIED]
    erp.change_line("PO-1001", 10, status="Met")
    org.Project_Requirement__c.before = [refusal(403)]
    with pytest.raises(SalesforceError):
        run(org)
    assert run(org) == [APPLIED]  # not lost


@pytest.mark.parametrize(
    ("change", "reason"),
    [
        ({"project_id": None}, "project_id is missing"),
        ({"description": " "}, "description is missing"),
        ({"order_id": "PO' OR Name != '"}, "characters that an ID cannot have"),
        ({"source_system": "other"}, "unknown source system"),
        ({"version": "2"}, "version is not a positive whole number"),
        ({"line": True}, "line is not a positive whole number"),
        ({"status": "Late"}, "unknown status"),
        ({"expected_date": "2027-02-30"}, "expected_date is not a date"),
        ({"expected_date": None}, "expected_date is not a date"),
    ],
)
def test_a_bad_message_is_set_aside_before_salesforce(change, reason):
    message = erp.read_outbox()[0] | change
    assert reason in problem_in(message)
    done = handle_messages(None, [message])  # there is no Salesforce to ask
    assert done["result"].tolist() == [ASIDE]


def test_the_erp_never_changes_a_line_without_its_message(monkeypatch):
    def broken(*_):
        raise OSError

    monkeypatch.setattr(erp, "write_message", broken)
    before = erp.read_lines()
    with pytest.raises(OSError):
        erp.change_line("PO-1001", 10, expected="2027-06-21")
    assert erp.read_lines() == before


def test_the_erp_starts_once_and_refuses_wrong_input():
    assert erp.start_orders() == 0
    with pytest.raises(ValueError, match="No order line"):
        erp.change_line("PO-9", 10, status="Met")
    with pytest.raises(ValueError):
        erp.change_line("PO-1001", 10, expected="2027-02-30")
    assert len(erp.read_outbox()) == 2


def test_the_erp_adds_more_orders_once_and_keeps_the_first_ones():
    erp.change_line("PO-1001", 10, status="Met")
    before = erp.read_lines()
    assert erp.start_orders(erp.MORE_LINES) == len(erp.MORE_LINES)
    assert erp.start_orders(erp.MORE_LINES) == 0
    assert erp.read_lines()[: len(before)] == before
    messages = erp.read_outbox()
    assert len(messages) == 3 + len(erp.MORE_LINES)
    assert not any(problem_in(message) for message in messages)


class LinkOrg:
    """One demo project, one public project, and a table for the links."""

    def __init__(self):
        self.names = {"PRJ-000001": "DEMO-Unit 1", "PRJ-000002": "Real project"}
        self.links, self.System_Reference__c = {}, self

    def query(self, text: str) -> dict:
        """A project by its number, or a link by its key."""
        key = re.search(r"= '([^']*)'", text)[1]
        if "FROM System_Reference__c" in text:
            return {"records": [self.links[key]] if key in self.links else []}
        name = self.names.get(key)
        return {"records": [{"Id": key, "Name": name}] if name else []}

    def create(self, fields: dict) -> None:
        """Add one link."""
        self.links[fields["Reference_Key__c"]] = fields


def test_a_project_number_is_linked_once_and_only_to_a_demo_project():
    org = LinkOrg()
    assert sync.link_project(org, "P-1001", "PRJ-000001") == "linked"
    assert sync.link_project(org, "P-1001", "PRJ-000001") == "already linked"
    assert list(org.links) == ["DEMO ERP|Project|P-1001"]
    org.names["PRJ-000003"] = "DEMO-Unit 3"
    for wanted, reason in (
        (("P-1002", "PRJ-000002"), "not a demo project"),
        (("P-1002", "PRJ-000009"), "not a demo project"),
        (("P-1001", "PRJ-000003"), "another project"),
        (("P'1", "PRJ-000001"), "letters, digits"),
    ):
        with pytest.raises(ValueError, match=reason):
            sync.link_project(org, *wanted)
    assert len(org.links) == 1


def test_a_part_that_arrived_is_open_again_with_a_new_date(monkeypatch, tmp_path):
    monkeypatch.setattr(erp, "ERP_PATH", tmp_path / "erp.db")
    erp.start_orders()
    erp.change_line("PO-1001", 10, status="Met")
    erp.change_line("PO-1001", 10, expected="2027-06-21")
    assert [m["status"] for m in erp.read_outbox()[-2:]] == ["Met", "Open"]
