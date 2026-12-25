"""Tests for the CRM load, with a fake Salesforce behind the real client library."""

import io
import json
import re
from urllib.parse import unquote, urlsplit

import pandas as pd
import pytest
import requests
from simple_salesforce import Salesforce

from gtperf.integration import crm as module
from gtperf.integration.crm import (
    CUSTOM_FIELDS,
    KEYS,
    count_in_crm,
    load_to_crm,
    ready_to_send,
    start_crm,
)

GOLDEN = pd.DataFrame(
    {
        "generator_key": ["1-CT 2A", "1-ST/1", "2-GT1", "3-GT1"],
        "plant_name": ["One", "One", "Two", "Three"],
        "operator_id": ["10", "10", "20", "30"],
        "operator": ["Operator A", "Operator A", "Operator B", "Operator C"],
        "capacity_mw": [100.0, 50.0, 70.0, 80.0],
        "start_year": [2001, 2002, 2003, 2004],
        "capacity_status": [
            "no conflict",
            "EIA value kept",
            "in conflict",
            "undecided",
        ],
        "start_year_status": [
            "no conflict",
            "both right",
            "no conflict",
            "no conflict",
        ],
    }
)


class FakeSalesforce(requests.adapters.BaseAdapter):
    """Answers like Salesforce: 201 created, 200 updated, 400 for a bad record."""

    def __init__(self):
        super().__init__()
        self.records = {"Account": {}, "Asset": {}}
        self.fields = {"Account": [], "Asset": []}
        for name, fields in CUSTOM_FIELDS.items():
            for field in fields:
                is_key = field == KEYS[name]
                described = {"name": field, "externalId": is_key, "unique": is_key}
                self.fields[name].append(described)

    def send(self, request, **kwargs):
        """Route one request and wrap the answer in a response."""
        code, body = self.answer(request)
        response = requests.Response()
        response.status_code, response.url = code, request.url
        response.request, response.raw = request, io.BytesIO(json.dumps(body).encode())
        return response

    def answer(self, request) -> tuple[int, object]:
        """The status code and body for one request."""
        url = urlsplit(request.url)
        path = url.path.split("/sobjects/")[-1].split("/")
        if request.method == "PATCH":
            name, field, key = path[0], path[1], unquote(path[2])
            assert field == KEYS[name]
            return self.upsert(name, key, json.loads(request.body))
        if path[-1] == "describe":
            return 200, {"fields": self.fields[path[0]]}
        name = re.search(r"FROM\W+(\w+?)(\+|%20)", url.query)[1]
        return 200, {"totalSize": len(self.records[name]), "records": []}

    def upsert(self, name: str, key: str, fields: dict) -> tuple[int, object]:
        """Create or update one record, as Salesforce does."""
        if name == "Asset":
            parent = fields["Account"][KEYS["Account"]]
            if parent not in self.records["Account"]:
                return 400, [{"message": "parent not found", "errorCode": "INVALID"}]
        created = key not in self.records[name]
        self.records[name].setdefault(key, {}).update(fields)
        return 201 if created else 200, {"created": created}

    def close(self):
        """Nothing to close."""


@pytest.fixture
def fake() -> FakeSalesforce:
    """An empty org with the custom fields already created."""
    return FakeSalesforce()


@pytest.fixture
def crm(fake) -> Salesforce:
    """The real client library, connected to the fake org."""
    session = requests.Session()
    session.mount("https://", fake)
    return Salesforce(instance="fake.salesforce.com", session_id="x", session=session)


def test_open_conflicts_are_held_back():
    assert ready_to_send(GOLDEN)["generator_key"].tolist() == ["1-CT 2A", "1-ST/1"]


def test_a_second_load_updates_and_adds_nothing(crm, fake):
    first = load_to_crm(crm, GOLDEN)
    assert first["result"].tolist() == ["created"] * 3
    corrected = GOLDEN.assign(capacity_mw=[110.0, 50.0, 70.0, 80.0])
    second = load_to_crm(crm, corrected)
    assert second["result"].tolist() == ["updated"] * 3
    assert (count_in_crm(crm, "Account"), count_in_crm(crm, "Asset")) == (1, 2)
    assert fake.records["Asset"]["1-CT 2A"]["Capacity_MW__c"] == 110


def test_each_asset_carries_its_values_and_its_operator(crm, fake):
    load_to_crm(crm, GOLDEN)
    assert fake.records["Account"] == {"10": {"Name": "Operator A"}}
    asset = fake.records["Asset"]["1-ST/1"]
    assert asset["Account"] == {"EIA_Operator_ID__c": "10"}
    assert (asset["Capacity_MW__c"], asset["Start_Year__c"]) == (50, 2002)
    assert "Capacity: EIA value kept. Start year: both right." in asset["Description"]


def test_one_bad_record_does_not_stop_the_others(crm, fake, monkeypatch):
    real = fake.upsert

    def refuse_one(name, key, fields):
        bad = [{"message": "value too long", "errorCode": "STRING_TOO_LONG"}]
        return (400, bad) if key == "1-CT 2A" else real(name, key, fields)

    monkeypatch.setattr(fake, "upsert", refuse_one)
    results = load_to_crm(crm, GOLDEN).set_index("key")
    assert results["result"].to_dict() == {
        "10": "created",
        "1-CT 2A": "failed",
        "1-ST/1": "created",
    }
    assert "value too long" in results.loc["1-CT 2A", "reason"]


def test_a_wrong_setup_stops_before_anything_is_sent(crm, fake):
    fake.fields["Asset"].pop()
    fake.fields["Account"][0]["unique"] = False
    message = "must be External ID.*Start_Year__c not found"
    with pytest.raises(RuntimeError, match=message):
        load_to_crm(crm, GOLDEN)
    assert fake.records == {"Account": {}, "Asset": {}}


def test_sign_in_needs_every_setting_and_accepts_a_full_address(monkeypatch):
    monkeypatch.setattr(module, "load_dotenv", lambda path: None)
    monkeypatch.setattr(module, "Salesforce", lambda **settings: settings)
    monkeypatch.setenv("SALESFORCE_DOMAIN", "https://my-org.develop.my.salesforce.com/")
    monkeypatch.setenv("SALESFORCE_KEY", "key")
    monkeypatch.delenv("SALESFORCE_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="SALESFORCE_SECRET"):
        start_crm()
    monkeypatch.setenv("SALESFORCE_SECRET", "secret")
    assert start_crm()["domain"] == "my-org.develop.my"
