"""Tests for the Salesforce setup files in salesforce/. Nothing is sent."""

import inspect
import re
from xml.etree import ElementTree

from gtperf.config import PROJECT_ROOT
from gtperf.integration import requirements_sync as sync
from gtperf.integration.crm import CUSTOM_FIELDS
from gtperf.integration.setup_crm import SAVED_BEFORE

FOLDER = PROJECT_ROOT / "salesforce"
NAMESPACE = "{http://soap.sforce.com/2006/04/metadata}"
MADE_BY_HAND = {f"{name}.{f}" for name, fields in CUSTOM_FIELDS.items() for f in fields}


def read(path) -> ElementTree.Element:
    """One setup file, without the namespace in front of every tag."""
    root = ElementTree.parse(path).getroot()
    for element in root.iter():
        element.tag = element.tag.removeprefix(NAMESPACE)
    return root


OBJECTS = {path.stem: read(path) for path in (FOLDER / "objects").glob("*.object")}
PERMISSIONS = read(FOLDER / "permissionsets/Master_Data_Integration.permissionset")
STEWARD = read(FOLDER / "permissionsets/Master_Data_Steward.permissionset")


def names(tag: str) -> set[str]:
    """Object.name of every field or rule in the setup files."""
    return {
        f"{name}.{item.findtext('fullName')}"
        for name, root in OBJECTS.items()
        for item in root.findall(tag)
    }


def test_the_package_lists_every_file_and_nothing_else():
    package = {
        types.findtext("name"): {member.text for member in types.findall("members")}
        for types in read(FOLDER / "package.xml").findall("types")
    }
    custom = {name for name in OBJECTS if name.endswith("__c")}
    assert package["CustomObject"] == custom
    on_standard = {n for n in names("fields") if n.split(".")[0] not in custom}
    assert package["CustomField"] == on_standard
    rules = {n for n in names("validationRules") if n.split(".")[0] not in custom}
    assert package["ValidationRule"] == rules


def test_every_rule_uses_fields_that_exist():
    known = {name.split(".")[1] for name in names("fields") | MADE_BY_HAND}
    for name, root in OBJECTS.items():
        for rule in root.findall("validationRules"):
            formula = rule.findtext("errorConditionFormula")
            used = set(re.findall(r"\w+__c", formula))
            assert used <= known, (name, rule.findtext("fullName"))
            assert formula.count("(") == formula.count(")")


def test_each_master_record_has_an_id_that_only_salesforce_issues():
    prefixes = {}
    for name, root in OBJECTS.items():
        for field in root.findall("fields"):
            if field.findtext("fullName") == "Enterprise_ID__c":
                assert field.findtext("type") == "AutoNumber"
                assert field.findtext("externalId") == "true"
                prefixes[name] = field.findtext("displayFormat")
    assert prefixes == {
        "Account": "CUST-{000000}",
        "Asset": "AST-{000000}",
        "Opportunity": "OPP-{000000}",
        "Installation_Project__c": "PRJ-{000000}",
    }


def test_the_integration_user_can_add_but_never_change_or_delete():
    for rights in PERMISSIONS.findall("objectPermissions"):
        name = rights.findtext("object")
        for right in ("allowDelete", "modifyAllRecords"):
            assert rights.findtext(right) == "false", name
        # The one exception: what a project needs. Never the project itself.
        can_change = rights.findtext("allowEdit") == "true"
        assert can_change is (name == "Project_Requirement__c")
    fields = {f.findtext("field") for f in PERMISSIONS.findall("fieldPermissions")}
    # Standard fields that Salesforce hides from a new user. The public-data load needs them.
    standard = {"Asset.AccountId", "Asset.Description"}
    assert standard <= fields <= names("fields") | MADE_BY_HAND | standard


def test_the_steward_sees_every_new_field_and_deletes_nothing():
    listed = {f.findtext("field") for f in STEWARD.findall("fieldPermissions")}
    always_visible = {  # Salesforce refuses a required field in this list
        f"{name}.{field.findtext('fullName')}"
        for name, root in OBJECTS.items()
        for field in root.findall("fields")
        if field.findtext("required") == "true"
        or field.findtext("type") == "MasterDetail"
    }
    assert listed == names("fields") - always_visible
    rights = STEWARD.findall("objectPermissions")
    assert {right.findtext("allowDelete") for right in rights} == {"false"}
    integration = {f.findtext("field") for f in PERMISSIONS.findall("fieldPermissions")}
    assert not integration & always_visible


def test_each_new_object_has_a_tab_and_a_layout_with_all_its_fields():
    for name in (n for n in OBJECTS if n.endswith("__c")):
        assert (FOLDER / f"tabs/{name}.tab").exists()
        layout = read(next((FOLDER / "layouts").glob(f"{name}-*.layout")))
        shown = {f"{name}.{field.text}" for field in layout.iter("field")}
        own = {field for field in names("fields") if field.startswith(f"{name}.")}
        assert own <= shown


def test_every_object_with_numbers_is_known_as_saved_before():
    for name, root in OBJECTS.items():
        numbered = [e for e in root.iter("type") if e.text == "AutoNumber"]
        fields = {field.findtext("fullName") for field in root.findall("fields")}
        assert not numbered or fields & SAVED_BEFORE, name


def test_the_flows_are_active_listed_and_use_fields_that_exist():
    package = (FOLDER / "package.xml").read_text(encoding="utf-8")
    known = {name.split(".")[1] for name in names("fields")}
    flows = list((FOLDER / "flows").glob("*.flow"))
    assert len(flows) == 2
    for path in flows:
        flow, text = read(path), path.read_text(encoding="utf-8")
        assert f"<members>{path.stem}</members>" in package
        assert flow.findtext("status") == "Active"
        assert set(re.findall(r"\$Record\.(\w+__c)", text)) <= known
        steps = {e.findtext("name") for e in flow if e.find("name") is not None}
        targets = {e.text for e in flow.iter("targetReference")}
        assert targets <= steps


def test_the_integration_sends_only_fields_that_exist():
    def sent_by(function: object) -> set[str]:
        return set(re.findall(r'"(\w+__c)":', inspect.getsource(function)))

    def fields_of(name: str) -> set[str]:
        return {n.split(".")[1] for n in names("fields") if n.startswith(f"{name}.")}

    assert sent_by(sync.apply_message) == fields_of("Project_Requirement__c")
    others = {"Account__c", "Asset__c", "Opportunity__c", "Valid_To__c"}
    assert sent_by(sync.link_project) == fields_of("System_Reference__c") - others
    # No other function in the module may write a field.
    assert sent_by(sync) == sent_by(sync.apply_message) | sent_by(sync.link_project)


def test_the_setup_files_name_no_org():
    for path in FOLDER.rglob("*.*"):
        assert "salesforce.com/" not in path.read_text(encoding="utf-8").replace(
            "soap.sforce.com/", ""
        )
