"""Tests for the read-only comparison between Salesforce and the golden record."""

import pytest
import requests
from simple_salesforce import Salesforce
from test_crm import GOLDEN, FakeSalesforce

from gtperf.integration.crm import load_to_crm
from gtperf.integration.crm_check import (
    compare,
    expected_records,
    proposals,
    read_only,
    read_records,
)


@pytest.fixture
def fake() -> FakeSalesforce:
    """An org without records."""
    return FakeSalesforce()


@pytest.fixture
def crm(fake) -> Salesforce:
    """The real client library, connected to the fake org."""
    session = requests.Session()
    session.mount("https://", fake)
    return Salesforce(instance="fake.salesforce.com", session_id="x", session=session)


def test_the_locked_connection_refuses_every_change(crm, fake):
    locked = read_only(crm)
    with pytest.raises(PermissionError):
        load_to_crm(locked, GOLDEN)
    with pytest.raises(PermissionError):
        locked.Account.create({"Name": "New"})
    with pytest.raises(PermissionError):
        locked.Account.delete("001")
    assert fake.records == {"Account": {}, "Asset": {}}


def test_a_fresh_load_matches_in_every_value(crm):
    load_to_crm(crm, GOLDEN)
    for name, expected in expected_records(GOLDEN).items():
        result = compare(expected, read_records(read_only(crm), name))
        assert result["expected"] == result["found"] > 0
        assert result["missing"] == result["extra"] == result["repeated"] == 0
        assert result["values compared"] > 0
        assert result["different values"] == 0


def test_a_missing_an_extra_and_a_changed_record_are_found(crm, fake):
    load_to_crm(crm, GOLDEN)
    assets = fake.records["Asset"]
    assets["1-CT 2A"]["Capacity_MW__c"] = 99.0
    assets["9-X"] = assets.pop("1-ST/1")
    expected, found = expected_records(GOLDEN)["Asset"], read_records(crm, "Asset")
    result = compare(expected, found)
    assert (result["missing"], result["extra"]) == (1, 1)
    assert result["different values"] == 1
    assert proposals(expected, found).to_numpy().tolist() == [
        ["1-CT 2A", "Capacity_MW__c", 99.0, 100.0]
    ]
