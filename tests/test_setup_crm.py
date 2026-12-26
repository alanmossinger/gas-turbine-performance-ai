"""Tests for sending the setup files, with a stand-in for Salesforce."""

import zipfile

import pytest
from simple_salesforce.exceptions import SalesforceMalformedRequest

from gtperf.integration.setup_crm import (
    describe,
    pack,
    send_setup,
    stop_in_production,
    without_number,
)

DETAIL = {"total_count": "3", "deployed_count": "2", "failed_count": "1"}
ERROR = {"file": "objects/Asset.object", "message": "Unknown field"}


class FakeOrg:
    """Remembers what it was asked, and answers after one look."""

    def __init__(self, edition: str = "Developer Edition", sandbox: bool = False):
        self.org = {"OrganizationType": edition, "IsSandbox": sandbox}
        self.asked = []
        self.states = ["InProgress", "Failed"]
        self.fields = {"Account": ["Name"], "Asset": ["Name", "Enterprise_ID__c"]}

    def toolingexecute(self, action: str, params: dict) -> dict:
        """The definitions of all fields, also the hidden ones."""
        name = params["q"].split("'")[1]
        fields = self.fields.get(name, [])
        return {"records": [{"QualifiedApiName": field} for field in fields]}

    def query(self, text: str) -> dict:
        """The type of org."""
        return {"records": [self.org]}

    def deploy(self, packed, sandbox: bool, **switches) -> dict:
        """Accept the files."""
        self.asked.append(switches)
        return {"asyncId": "1", "state": "Queued"}

    def checkDeployStatus(self, number: str) -> dict:
        """First still working, then finished."""
        detail = DETAIL | {"errors": [ERROR]}
        return {"state": self.states.pop(0), "deployment_detail": detail}


def test_the_zip_has_the_package_list_at_the_top():
    names = zipfile.ZipFile(pack()).namelist()
    assert "package.xml" in names
    assert "objects/System_Reference__c.object" in names


def test_only_a_new_number_field_numbers_the_existing_records():
    new = without_number(FakeOrg())
    assert "Account" in new and "System_Reference__c" in new
    assert "Asset" not in new  # it has numbers already; a restart would repeat them
    files = zipfile.ZipFile(pack(new))
    for name, first_time in (("Account", True), ("Asset", False)):
        text = files.read(f"objects/{name}.object").decode()
        assert ("<startingNumber>1<" in text) is first_time
        assert ("<populateExistingRows>true<" in text) is first_time


def test_only_the_word_save_turns_the_test_into_a_change():
    org = FakeOrg()
    status = send_setup(org, save=False, wait=0)
    assert org.asked[0]["checkOnly"] == "true"  # not Python's True
    assert set(org.asked[0].values()) <= {"true", "false"}
    assert describe(status).splitlines() == [
        "Failed: 2 of 3 parts passed, 1 failed",
        "- objects/Asset.object: Unknown field",
    ]
    org.states = ["Succeeded"]
    send_setup(org, save=True, wait=0)
    assert org.asked[1]["checkOnly"] == "false"
    assert org.asked[1]["rollbackOnError"] == "true"


def test_a_production_org_is_refused():
    stop_in_production(FakeOrg())
    stop_in_production(FakeOrg("Enterprise Edition", sandbox=True))
    with pytest.raises(RuntimeError, match="production"):
        stop_in_production(FakeOrg("Enterprise Edition"))


class HiddenOrg:
    """The integration user may not read the type of the org."""

    def __init__(self, address: str, code: str = "INVALID_TYPE"):
        self.sf_instance = address
        self.code = code

    def query(self, text: str) -> dict:
        """Refuse, as Salesforce does."""
        content = [{"message": "not supported", "errorCode": self.code}]
        raise SalesforceMalformedRequest("url", 400, "query", content)


def test_without_the_type_of_the_org_the_address_decides():
    for word in ("develop", "sandbox", "trailblaze"):
        stop_in_production(HiddenOrg(f"my-org.{word}.my.salesforce.com"))
    for address in (
        "my-org.my.salesforce.com",
        "sandbox.my.salesforce.com",
        "trailblaze-dev-ed.my.salesforce.com",
        "my-org.trailblaze.my.salesforce.com.example.com",
    ):
        with pytest.raises(RuntimeError, match="production"):
            stop_in_production(HiddenOrg(address))


def test_another_error_does_not_count_as_a_practice_org():
    org = HiddenOrg("my-org.develop.my.salesforce.com", "MALFORMED_QUERY")
    with pytest.raises(SalesforceMalformedRequest):
        stop_in_production(org)


def test_a_missing_answer_is_an_error():
    org = FakeOrg()
    org.states = ["InProgress"] * 3
    with pytest.raises(TimeoutError):
        send_setup(org, save=False, wait=0, tries=3)
