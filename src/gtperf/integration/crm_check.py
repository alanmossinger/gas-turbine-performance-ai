"""Compare Salesforce with the golden record: python -m gtperf.integration.crm_check

It only reads. The connection refuses every request that could change something.
Salesforce is the master, so a different value is a proposal for a person to decide.
Nothing changes it automatically. The counts are saved in reports/crm_check.csv.
"""

import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from simple_salesforce import Salesforce

from gtperf.config import INTERIM_DIR, REPORTS_DIR
from gtperf.integration.crm import (
    KEYS,
    SOURCE,
    build_accounts,
    build_assets,
    check_setup,
    ready_to_send,
    start_crm,
)

FIELDS = {
    "Account": ["Name", *SOURCE],
    "Asset": ["Name", "Capacity_MW__c", "Start_Year__c", "Description", *SOURCE],
}
RESULT_PATH = REPORTS_DIR / "crm_check.csv"
OPERATOR = f"Account.{KEYS['Account']}"  # the operator an asset is linked to


def read_only(crm: Salesforce) -> Salesforce:
    """Lock the connection: a request that is not a GET stops before it is sent."""
    send = crm.session.request

    def only_get(method: str, url: str, **options: object) -> object:
        if method.upper() != "GET":
            raise PermissionError(f"{method} refused: this connection only reads")
        return send(method, url, **options)

    crm.session.request = only_get
    return crm


def expected_records(golden: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """What Salesforce should hold, one table per object, by external ID."""
    ready = ready_to_send(golden)
    accounts = pd.DataFrame.from_dict(build_accounts(ready), orient="index")
    assets = pd.DataFrame.from_dict(build_assets(ready), orient="index")
    assets[OPERATOR] = assets.pop("Account").map(lambda link: link[KEYS["Account"]])
    return {"Account": accounts, "Asset": assets}


def read_records(crm: Salesforce, name: str) -> pd.DataFrame:
    """Every record of one object that carries our external ID."""
    key, columns = KEYS[name], [KEYS[name], *FIELDS[name]]
    if name == "Asset":
        columns.append(OPERATOR)
    query = f"SELECT {', '.join(columns)} FROM {name} WHERE {key} != null"
    rows = []
    for record in crm.query_all(query)["records"]:
        row = {column: record.get(column) for column in columns}
        if name == "Asset":
            row[OPERATOR] = (record["Account"] or {}).get(KEYS["Account"])
        rows.append(row)
    return pd.DataFrame(rows, columns=columns).set_index(key)


def proposals(expected: pd.DataFrame, found: pd.DataFrame) -> pd.DataFrame:
    """Each value where the public data now differs from the master."""
    both = expected.index.intersection(found.index)
    once = found[~found.index.duplicated()]
    rows = [
        (key, field, once.at[key, field], expected.at[key, field])
        for field in expected.columns
        for key in both
        if once.at[key, field] != expected.at[key, field]
    ]
    return pd.DataFrame(rows, columns=["key", "field", "in Salesforce", "proposed"])


def compare(expected: pd.DataFrame, found: pd.DataFrame) -> dict[str, object]:
    """Count the missing, extra and repeated records, and the different values."""
    both = expected.index.intersection(found.index)
    return {
        "expected": len(expected),
        "found": len(found),
        "missing": len(expected.index.difference(found.index)),
        "extra": len(found.index.difference(expected.index)),
        "repeated": int(found.index.duplicated().sum()),
        "values compared": len(both) * len(expected.columns),
        "different values": len(proposals(expected, found)),
    }


def save_result(results: dict[str, dict]) -> Path:
    """Write the counts per object, with the date, and return the file path."""
    table = pd.DataFrame.from_dict(results, orient="index").rename_axis("object")
    table["checked_on"] = datetime.now(UTC).date().isoformat()
    table.to_csv(RESULT_PATH)
    return RESULT_PATH


def main() -> None:
    """Compare everything. The command itself fails when something differs."""
    golden = pd.read_parquet(INTERIM_DIR / "golden_record.parquet")
    crm = read_only(start_crm())
    check_setup(crm)
    print("custom fields and unique external IDs: OK")
    results = {}
    for name, expected in expected_records(golden).items():
        found = read_records(crm, name)
        results[name] = compare(expected, found)
        print(name, results[name])
        if results[name]["different values"]:
            print("For a person to decide; Salesforce keeps its value until then:")
            print(proposals(expected, found).to_string(index=False))
    print(f"saved {save_result(results)}")
    kinds = ["missing", "extra", "repeated", "different values"]
    differences = sum(result[kind] for result in results.values() for kind in kinds)
    if differences:
        sys.exit(f"{differences} differences for a person to look at")


if __name__ == "__main__":
    main()
