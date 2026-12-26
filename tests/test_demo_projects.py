"""Tests for the extra demo projects, with a stand-in for Salesforce."""

import re
from datetime import date, timedelta

import pytest

from gtperf.integration import demo_projects
from gtperf.integration.demo_projects import UNITS, add_projects
from gtperf.simulators.erp import MORE_LINES


class ProjectOrg:
    """Keeps projects and links. A project is added with all its steps, or not."""

    sf_version = "59.0"

    def __init__(self, customers: int = 1, refuse: str = ""):
        self.customers, self.refuse = customers, refuse
        self.projects, self.links, self.System_Reference__c = {}, {}, self

    def query(self, text: str) -> dict:
        """The customer, a project by its name or number, or a link by its key."""
        key = re.search(r"= '([^']*)'", text)[1]
        if "FROM Account" in text:
            return {"records": [{"Id": "001"}] * self.customers}
        if "FROM System_Reference__c" in text:
            return {"records": [self.links[key]] if key in self.links else []}
        return {"records": [p for p in self.projects.values() if key in p.values()]}

    def restful(self, path: str, method: str, json: dict) -> dict:
        """Add the project of one request."""
        assert json["allOrNone"] is True
        steps = json["compositeRequest"]
        assert [s["referenceId"] for s in steps] == [
            "turbine",
            "opportunity",
            "project",
        ]
        assert all(s["body"]["Name"].startswith("DEMO-") for s in steps)
        project = steps[-1]["body"]
        assert project["Account__c"] == steps[0]["body"]["AccountId"] == "001"
        name = project["Name"]
        if self.refuse and self.refuse in name:
            body = [{"errorCode": "RULE", "message": "refused"}]
            return {"compositeResponse": [{"body": body}] * 3}
        number = f"PRJ-{len(self.projects) + 2:06}"
        self.projects[name] = {"Id": number, "Name": name, "Enterprise_ID__c": number}
        return {"compositeResponse": [{"body": {"id": "1"}}] * 3}

    def create(self, fields: dict) -> None:
        """Add one link."""
        self.links[fields["Reference_Key__c"]] = fields


def test_the_projects_are_added_and_linked_once():
    org = ProjectOrg()
    assert all("would be added" in line for line in add_projects(org, save=False))
    assert not org.projects and not org.links
    assert all("added as PRJ-" in line for line in add_projects(org, save=True))
    assert len(org.projects) == len(org.links) == len(UNITS)
    again = add_projects(org, save=True)
    assert all("already there" in line and "already linked" in line for line in again)
    assert len(org.projects) == len(org.links) == len(UNITS)


def test_a_stop_in_the_middle_is_repaired_by_the_next_run():
    org = ProjectOrg(refuse="Unit 4")
    with pytest.raises(RuntimeError, match="Unit 4 installation was not added"):
        add_projects(org, save=True)
    assert len(org.projects) == 2
    org.refuse = ""
    org.links.popitem()  # as if the run had stopped before the last link
    add_projects(org, save=True)
    assert len(org.projects) == len(org.links) == len(UNITS)


@pytest.mark.parametrize("customers", [0, 2])
def test_nothing_is_added_without_exactly_one_demo_customer(customers):
    org = ProjectOrg(customers)
    with pytest.raises(RuntimeError, match="Expected one"):
        add_projects(org, save=True)
    assert not org.projects


def test_the_orders_give_the_dashboard_different_answers():
    """The rule of the Flow Set_Readiness, before any person confirms a project."""
    assert {line[2] for line in MORE_LINES} == {unit[1] for unit in UNITS}
    found = []
    for _, erp_number, target_text in UNITS:
        target = date.fromisoformat(target_text)
        days = [date.fromisoformat(x[6]) for x in MORE_LINES if x[2] == erp_number]
        if max(days) > target:
            found.append("Blocked")
        elif max(days) >= target - timedelta(14):
            found.append("At risk")
        else:
            found.append("Not assessed")
    assert found == ["Not assessed", "At risk", "Blocked", "Blocked", "Not assessed"]


def test_only_the_word_add_changes_salesforce(monkeypatch):
    org, saved = ProjectOrg(), []
    monkeypatch.setattr(demo_projects, "start_crm", lambda: org)
    monkeypatch.setattr(demo_projects, "stop_in_production", lambda crm: None)
    monkeypatch.setattr(
        demo_projects, "add_projects", lambda crm, save: saved.append(save) or []
    )
    demo_projects.main([])
    demo_projects.main(["add"])
    with pytest.raises(SystemExit):
        demo_projects.main(["everything"])
    assert saved == [False, True]
