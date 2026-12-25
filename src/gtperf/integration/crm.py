"""Load the golden record into a CRM: one account per operator, one asset per generator.

A generator is sent only when it has no open conflict. Every record is matched on an
external ID, so a second run updates the same records and never adds duplicates.
The CRM is a free Salesforce Developer Edition org, standing in for a company's CRM.
"""

import os
import sys

import pandas as pd
from dotenv import load_dotenv
from simple_salesforce import Salesforce, format_external_id
from simple_salesforce.exceptions import (
    SalesforceMalformedRequest,
    SalesforceMoreThanOneRecord,
)

from gtperf.config import EIA860_YEAR, PROJECT_ROOT
from gtperf.golden_record import update_golden_record

# The external ID of each object: the field Salesforce matches on.
KEYS = {"Account": "EIA_Operator_ID__c", "Asset": "EIA_Generator_Key__c"}
# Custom fields that must exist in the org before the first load.
CUSTOM_FIELDS = {
    "Account": [KEYS["Account"]],
    "Asset": [KEYS["Asset"], "Capacity_MW__c", "Start_Year__c"],
}
STILL_OPEN = ["in conflict", "undecided"]
SETTINGS = ["SALESFORCE_DOMAIN", "SALESFORCE_KEY", "SALESFORCE_SECRET"]


def ready_to_send(golden: pd.DataFrame) -> pd.DataFrame:
    """The generators with no open conflict in capacity or start year."""
    status = golden[["capacity_status", "start_year_status"]]
    return golden[~status.isin(STILL_OPEN).any(axis=1)]


def build_accounts(ready: pd.DataFrame) -> dict[str, dict]:
    """Operator ID -> the account fields to send."""
    operators = ready.drop_duplicates("operator_id")
    return {row.operator_id: {"Name": row.operator} for row in operators.itertuples()}


def build_assets(ready: pd.DataFrame) -> dict[str, dict]:
    """Generator key -> the asset fields to send, linked to its operator's account."""
    return {
        row.generator_key: {
            "Name": f"{row.plant_name} {row.generator_key}",
            "Account": {KEYS["Account"]: row.operator_id},
            "Capacity_MW__c": float(row.capacity_mw),
            "Start_Year__c": int(row.start_year),
            "Description": (
                f"Capacity: {row.capacity_status}. Start year: {row.start_year_status}."
                f" Public data, EIA-860 {EIA860_YEAR} and EPA."
            ),
        }
        for row in ready.itertuples()
    }


def start_crm() -> Salesforce:
    """Sign in with the settings in .env; stop if one is missing."""
    load_dotenv(PROJECT_ROOT / ".env")
    missing = [name for name in SETTINGS if not os.getenv(name)]
    if missing:
        raise RuntimeError(f"Add to the .env file: {', '.join(missing)}")
    domain, key, secret = (os.environ[name].strip() for name in SETTINGS)
    domain = domain.removeprefix("https://").strip("/").removesuffix(".salesforce.com")
    return Salesforce(domain=domain, consumer_key=key, consumer_secret=secret)


def check_setup(crm: Salesforce) -> None:
    """Stop before the load if a custom field is missing or a key is not unique."""
    problems = []
    for name, needed in CUSTOM_FIELDS.items():
        described = getattr(crm, name).describe()["fields"]
        fields = {field["name"]: field for field in described}
        problems += [f"{name}.{f} not found" for f in needed if f not in fields]
        key = fields.get(KEYS[name], {"externalId": True, "unique": True})
        if not (key["externalId"] and key["unique"]):
            problems.append(f"{name}.{KEYS[name]} must be External ID and Unique")
    if problems:
        raise RuntimeError("Fix in Salesforce first: " + "; ".join(problems))


def send(crm: Salesforce, name: str, records: dict[str, dict]) -> pd.DataFrame:
    """Create or update each record by external ID; a bad record stops no other."""
    results = []
    for key, fields in records.items():
        address = format_external_id(KEYS[name], key)
        try:
            code = getattr(crm, name).upsert(address, fields)
            result, reason = ("created" if code == 201 else "updated"), ""
        except (SalesforceMalformedRequest, SalesforceMoreThanOneRecord) as error:
            result, reason = "failed", str(error.content)
        results.append({"object": name, "key": key, "result": result, "reason": reason})
    return pd.DataFrame(results, columns=["object", "key", "result", "reason"])


def count_in_crm(crm: Salesforce, name: str) -> int:
    """How many records in the CRM carry our external ID."""
    query = f"SELECT COUNT() FROM {name} WHERE {KEYS[name]} != null"
    return crm.query(query)["totalSize"]


def load_to_crm(crm: Salesforce, golden: pd.DataFrame) -> pd.DataFrame:
    """Check the setup, then send the accounts first and the assets second."""
    check_setup(crm)
    ready = ready_to_send(golden)
    accounts = send(crm, "Account", build_accounts(ready))
    assets = send(crm, "Asset", build_assets(ready))
    return pd.concat([accounts, assets], ignore_index=True)


if __name__ == "__main__":
    golden = update_golden_record()
    ready = ready_to_send(golden)
    accounts, assets = build_accounts(ready), build_assets(ready)
    print(f"ready: {len(accounts)} accounts, {len(assets)} assets")
    print(f"held back, conflict still open: {len(golden) - len(ready)} generators")
    if sys.argv[1:] == ["load"]:
        crm = start_crm()
        results = load_to_crm(crm, golden)
        print(results.groupby(["object", "result"]).size().to_string())
        for row in results[results["result"] == "failed"].itertuples():
            print(f"failed: {row.object} {row.key}: {row.reason}")
        for name in KEYS:
            print(f"{name} records now in the CRM: {count_in_crm(crm, name)}")
    else:
        print("example:", next(iter(assets.items())))
        print("Nothing was sent. Add the word load to send the records.")
