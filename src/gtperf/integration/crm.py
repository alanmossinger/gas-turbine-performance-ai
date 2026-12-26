"""Add new records to Salesforce: one account per operator, one asset per generator.

Salesforce is the master. The load adds a record that is missing and never changes one
that is there, so a correction made in Salesforce stays. To see where the public data
now says something else, run crm_check. A generator is sent only when both fields are
settled and its identity is complete.
The org is a free Salesforce Developer Edition, standing in for a company's CRM.
"""

import os
import sys
from functools import partial

import pandas as pd
from dotenv import load_dotenv
from simple_salesforce import Salesforce
from simple_salesforce.exceptions import SalesforceMalformedRequest

from gtperf.config import EIA860_YEAR, PROJECT_ROOT
from gtperf.golden_record import STATUS, update_golden_record

# The external ID of each object: the field Salesforce matches on.
KEYS = {
    "Account": "EIA_Operator_ID__c",
    "Asset": "EIA_Generator_Key__c",
    "System_Reference__c": "Reference_Key__c",
}
# Every record from this load is public data; Salesforce keeps invented ones apart.
SOURCE = {"Record_Source__c": "Public data"}
# Custom fields that must exist in the org before the first load.
CUSTOM_FIELDS = {
    "Account": [KEYS["Account"], *SOURCE],
    "Asset": [KEYS["Asset"], "Capacity_MW__c", "Start_Year__c", *SOURCE],
}
# Only these are sent, so a new or unknown status is always held back.
SETTLED = ["no conflict", STATUS["A"], STATUS["B"], STATUS["C"]]
IDENTITY = ["generator_key", "plant_name", "operator_id", "operator"]
TIMEOUT = 60  # seconds for one answer
SETTINGS = ["SALESFORCE_DOMAIN", "SALESFORCE_KEY", "SALESFORCE_SECRET"]


def ready_to_send(golden: pd.DataFrame) -> pd.DataFrame:
    """The generators with both fields settled and every identity field filled in."""
    status = golden[["capacity_status", "start_year_status"]]
    settled = status.isin(SETTLED).all(axis=1)
    filled = golden[IDENTITY].astype("string").apply(lambda column: column.str.strip())
    known = ~filled.isin(["", "nan", "None"]) & filled.notna()
    return golden[settled & known.all(axis=1)]


def build_accounts(ready: pd.DataFrame) -> dict[str, dict]:
    """Operator ID -> the account fields to send."""
    operators = ready.drop_duplicates("operator_id")
    return {
        row.operator_id: {"Name": row.operator, **SOURCE}
        for row in operators.itertuples()
    }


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
            **SOURCE,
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
    crm = Salesforce(domain=domain, consumer_key=key, consumer_secret=secret)
    # Without a limit, a call that gets no answer would wait forever.
    crm.session.request = partial(crm.session.request, timeout=TIMEOUT)
    return crm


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


def keys_in_crm(crm: Salesforce, name: str) -> set[str]:
    """The external IDs that Salesforce already holds for one object."""
    query = f"SELECT {KEYS[name]} FROM {name} WHERE {KEYS[name]} != null"
    return {record[KEYS[name]] for record in crm.query_all(query)["records"]}


def add_missing(crm: Salesforce, name: str, records: dict[str, dict]) -> pd.DataFrame:
    """Create the records that are missing; a bad record stops no other.

    The key is unique in Salesforce, so two runs at once cannot add a record twice.
    """
    there = keys_in_crm(crm, name)
    results = []
    for key, fields in records.items():
        result, reason = "already there", ""
        if key not in there:
            try:
                getattr(crm, name).create({KEYS[name]: key, **fields})
                result = "created"
            except SalesforceMalformedRequest as error:
                result, reason = "failed", str(error.content)
        results.append({"object": name, "key": key, "result": result, "reason": reason})
    return pd.DataFrame(results, columns=["object", "key", "result", "reason"])


def load_to_crm(crm: Salesforce, golden: pd.DataFrame) -> pd.DataFrame:
    """Check the setup, then add the accounts first and the assets second."""
    check_setup(crm)
    ready = ready_to_send(golden)
    accounts = add_missing(crm, "Account", build_accounts(ready))
    assets = add_missing(crm, "Asset", build_assets(ready))
    return pd.concat([accounts, assets], ignore_index=True)


def main(words: list[str]) -> None:
    """Show what is ready, or load it. A failed record fails the command."""
    golden = update_golden_record()
    ready = ready_to_send(golden)
    accounts, assets = build_accounts(ready), build_assets(ready)
    print(f"ready: {len(accounts)} accounts, {len(assets)} assets")
    print(f"held back: {len(golden) - len(ready)} generators")
    if words == ["load"]:
        crm = start_crm()
        results = load_to_crm(crm, golden)
        print(results.groupby(["object", "result"]).size().to_string())
        failed = results[results["result"] == "failed"]
        for row in failed.itertuples():
            print(f"failed: {row.object} {row.key}: {row.reason}")
        for name in CUSTOM_FIELDS:
            print(f"{name} records now in the CRM: {len(keys_in_crm(crm, name))}")
        if len(failed):
            sys.exit(f"{len(failed)} records failed")
    else:
        print("example:", next(iter(assets.items())))
        print("Nothing was sent. Add the word load to send the records.")


if __name__ == "__main__":
    main(sys.argv[1:])
