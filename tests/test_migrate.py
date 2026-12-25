"""Tests for the one-time migration, with stand-ins for Salesforce."""

import pandas as pd
import pytest
from simple_salesforce.exceptions import SalesforceMalformedRequest
from test_crm import GOLDEN

from gtperf.integration import migrate
from gtperf.integration.crm import ready_to_send
from gtperf.integration.migrate import build_references, mark_public, save_list

READY = ready_to_send(GOLDEN)  # generators 1-CT 2A and 1-ST/1, operator 10
LINKS = pd.DataFrame(
    [
        (5, "A", "CT 2A", 1, "CT 2A"),  # one unit, one generator: the same machine
        (6, "B", "ST/1", 1, "ST/1"),  # two units feed one steam turbine
        (6, "C", "ST/1", 1, "ST/1"),
        (7, "D", "GT1", 3, "GT1"),  # its generator is held back
    ],
    columns=[
        "epa_plant_id",
        "epa_unit_id",
        "epa_generator_id",
        "eia_plant_id",
        "eia_generator_id",
    ],
)


def test_only_the_same_machine_gets_an_identity_link():
    links = build_references(READY, LINKS)
    assert set(links) == {
        "EIA|Account|10",
        "EIA|Asset|1-CT 2A",
        "EIA|Asset|1-ST/1",
        "EPA|Asset|5-A",
    }
    epa = links["EPA|Asset|5-A"]
    assert epa["Asset__r"] == {"EIA_Generator_Key__c": "1-CT 2A"}
    assert (epa["Matched_By__c"], epa["Status__c"]) == ("Crosswalk", "Active")


def test_a_repeated_link_stops_the_migration():
    with pytest.raises(ValueError, match="same key"):
        build_references(pd.concat([READY, READY]), LINKS)


class FakeTable:
    """One object: remembers the changes, and can refuse one record."""

    def __init__(self, name: str, log: list):
        self.name, self.log = name, log

    def update(self, record_id: str, fields: dict) -> int:
        """Change one record, or refuse it."""
        if record_id == "bad":
            raise SalesforceMalformedRequest("url", 400, self.name, "rule failed")
        self.log.append((self.name, record_id, fields))
        return 204


class FakeOrg:
    """One account and two assets of ours, all unmarked."""

    def __init__(self):
        self.log, self.queries = [], []
        self.Account = FakeTable("Account", self.log)
        self.Asset = FakeTable("Asset", self.log)

    def query_all(self, query: str) -> dict:
        """The unmarked records of one object."""
        self.queries.append(query)
        if "FROM Account" in query:
            return {"records": [{"Id": "a1", "EIA_Operator_ID__c": "10"}]}
        ids = [("s1", "1-A"), ("bad", "1-B")]
        return {"records": [{"Id": i, "EIA_Generator_Key__c": k} for i, k in ids]}


def test_accounts_are_marked_first_and_one_refusal_stops_no_other():
    org = FakeOrg()
    result = mark_public(org)
    mark = {"Record_Source__c": "Public data"}
    assert org.log == [("Account", "a1", mark), ("Asset", "s1", mark)]
    assert result["result"].tolist() == ["marked", "marked", "failed"]
    assert "rule failed" in result.loc[2, "reason"]
    # Only our own records, and only those without a mark.
    assert all("!= null AND Record_Source__c = null" in q for q in org.queries)


def test_the_undo_list_grows_and_is_never_replaced(tmp_path, monkeypatch):
    monkeypatch.setattr(migrate, "INTERIM_DIR", tmp_path)
    save_list(pd.DataFrame({"key": ["a"]}), "mark")
    path = save_list(pd.DataFrame({"key": ["b"]}), "mark")
    assert pd.read_parquet(path)["key"].tolist() == ["a", "b"]
