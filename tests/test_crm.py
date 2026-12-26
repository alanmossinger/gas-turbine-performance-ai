"""Tests for the CRM load, with a fake Salesforce behind the real client library."""

import io
import json
import re
from urllib.parse import urlsplit

import pandas as pd
import pytest
import requests
from simple_salesforce import Salesforce

from gtperf.integration import crm as module
from gtperf.integration.crm import (
    CUSTOM_FIELDS,
    KEYS,
    keys_in_crm,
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
    """Answers like Salesforce: 201 created, 400 for a bad or repeated record."""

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
        path = url.path.split("/sobjects/")[-1].strip("/").split("/")
        if request.method == "POST":
            fields = json.loads(request.body)
            return self.create(path[0], fields.pop(KEYS[path[0]]), fields)
        assert request.method == "GET", "the load must never change a record"
        if path[-1] == "describe":
            return 200, {"fields": self.fields[path[0]]}
        name = re.search(r"FROM\W+(\w+?)(\+|%20)", url.query)[1]
        rows = [
            {KEYS[name]: key, "Account": None, **fields}
            for key, fields in self.records[name].items()
        ]
        return 200, {"totalSize": len(rows), "done": True, "records": rows}

    def create(self, name: str, key: str, fields: dict) -> tuple[int, object]:
        """Create one record; refuse a missing parent or a repeated key."""
        if name == "Asset":
            parent = fields["Account"][KEYS["Account"]]
            if parent not in self.records["Account"]:
                return 400, [{"message": "parent not found", "errorCode": "INVALID"}]
        if key in self.records[name]:
            return 400, [{"message": "duplicate value", "errorCode": "DUPLICATE_VALUE"}]
        self.records[name][key] = fields
        return 201, {"id": key, "success": True, "errors": []}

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


def test_an_unknown_status_or_an_incomplete_identity_is_held_back():
    first = GOLDEN.head(1)
    assert len(ready_to_send(first)) == 1
    for column, value in [
        ("capacity_status", "value not usable"),
        ("start_year_status", "something new"),
        ("capacity_status", None),
        ("operator_id", None),
        ("operator", "nan"),
        ("plant_name", " "),
    ]:
        changed = first.astype({column: object}).assign(**{column: value})
        assert ready_to_send(changed).empty, (column, value)


def test_a_second_load_adds_nothing_and_keeps_a_correction(crm, fake):
    first = load_to_crm(crm, GOLDEN)
    assert first["result"].tolist() == ["created"] * 3
    fake.records["Asset"]["1-CT 2A"]["Capacity_MW__c"] = 95.0  # corrected by a person
    new_source = GOLDEN.assign(capacity_mw=[110.0, 50.0, 70.0, 80.0])
    second = load_to_crm(crm, new_source)
    assert second["result"].tolist() == ["already there"] * 3
    assert keys_in_crm(crm, "Asset") == {"1-CT 2A", "1-ST/1"}
    assert fake.records["Asset"]["1-CT 2A"]["Capacity_MW__c"] == 95.0


def test_salesforce_refuses_a_record_added_by_someone_else_meanwhile(
    crm, fake, monkeypatch
):
    load_to_crm(crm, GOLDEN)
    monkeypatch.setattr(module, "keys_in_crm", lambda crm, name: set())
    results = load_to_crm(crm, GOLDEN)
    assert results["result"].tolist() == ["failed"] * 3
    assert "DUPLICATE_VALUE" in results.loc[0, "reason"]
    assert len(fake.records["Asset"]) == 2


def test_each_asset_carries_its_values_and_its_operator(crm, fake):
    load_to_crm(crm, GOLDEN)
    source = "Public data"  # without it, Salesforce refuses the asset
    account = {"Name": "Operator A", "Record_Source__c": source}
    assert fake.records["Account"] == {"10": account}
    asset = fake.records["Asset"]["1-ST/1"]
    assert asset["Account"] == {"EIA_Operator_ID__c": "10"}
    assert asset["Record_Source__c"] == source
    assert (asset["Capacity_MW__c"], asset["Start_Year__c"]) == (50, 2002)
    assert "Capacity: EIA value kept. Start year: both right." in asset["Description"]


def test_one_bad_record_does_not_stop_the_others(crm, fake, monkeypatch):
    real = fake.create

    def refuse_one(name, key, fields):
        bad = [{"message": "value too long", "errorCode": "STRING_TOO_LONG"}]
        return (400, bad) if key == "1-CT 2A" else real(name, key, fields)

    monkeypatch.setattr(fake, "create", refuse_one)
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
    message = "must be External ID.*Record_Source__c not found"
    with pytest.raises(RuntimeError, match=message):
        load_to_crm(crm, GOLDEN)
    assert fake.records == {"Account": {}, "Asset": {}}


def test_sign_in_needs_every_setting_and_accepts_a_full_address(monkeypatch):
    monkeypatch.setattr(module, "load_dotenv", lambda path: None)
    called, asked = {}, {}

    class FakeSession:
        def request(self, *args, **options):
            asked.update(options)

    class FakeClient:
        def __init__(self, **settings):
            called.update(settings)
            self.session = FakeSession()

    monkeypatch.setattr(module, "Salesforce", FakeClient)
    monkeypatch.setenv("SALESFORCE_DOMAIN", "https://my-org.develop.my.salesforce.com/")
    monkeypatch.setenv("SALESFORCE_KEY", "key")
    monkeypatch.delenv("SALESFORCE_SECRET", raising=False)
    with pytest.raises(RuntimeError, match="SALESFORCE_SECRET"):
        start_crm()
    monkeypatch.setenv("SALESFORCE_SECRET", "secret")
    start_crm().session.request("GET", "url")
    assert called["domain"] == "my-org.develop.my"
    assert asked["timeout"] > 0  # a call without an answer ends
