"""Prepare the existing Salesforce records for their role as the master, once.

python -m gtperf.integration.migrate              shows what would change
python -m gtperf.integration.migrate mark         marks our records as public data
python -m gtperf.integration.migrate references   adds the links to EIA and EPA IDs

Every step saves a list of the records it touched, so that it can be undone.
"""

import sys
from datetime import date
from pathlib import Path

import pandas as pd
from simple_salesforce import Salesforce
from simple_salesforce.exceptions import SalesforceMalformedRequest

from gtperf.config import INTERIM_DIR
from gtperf.integration.crm import (
    CUSTOM_FIELDS,
    KEYS,
    SOURCE,
    add_missing,
    ready_to_send,
    start_crm,
)
from gtperf.master_data import (
    add_link_type,
    load_registry_sources,
    unit_generator_links,
)

REFERENCE = "System_Reference__c"


def reference(system: str, entity: str, source_id: str, key: str, how: str) -> dict:
    """One link: this ID in this system means the record with this EIA key."""
    return {
        "Source_System__c": system,
        "Entity__c": entity,
        "Source_Record_ID__c": source_id,
        "Matched_By__c": how,
        "Status__c": "Active",
        "Valid_From__c": date.today().isoformat(),
        f"{entity}__r": {KEYS[entity]: key},
    }


def build_references(ready: pd.DataFrame, links: pd.DataFrame) -> dict[str, dict]:
    """Reference key -> its fields. An EPA unit counts only if it is one generator."""
    operators, generators = ready["operator_id"].unique(), ready["generator_key"]
    rows = [reference("EIA", "Account", k, k, "Exact ID") for k in operators]
    rows += [reference("EIA", "Asset", k, k, "Exact ID") for k in generators]
    links = add_link_type(links)
    links["key"] = links["eia_plant_id"].astype(str) + "-" + links["eia_generator_id"]
    same = links[links["link_type"].eq("one-to-one")]
    same = same[same["key"].isin(ready["generator_key"])]
    rows += [
        reference(
            "EPA", "Asset", f"{r.epa_plant_id}-{r.epa_unit_id}", r.key, "Crosswalk"
        )
        for r in same.itertuples()
    ]
    parts = ["Source_System__c", "Entity__c", "Source_Record_ID__c"]
    named = {"|".join(row[part] for part in parts): row for row in rows}
    if len(named) != len(rows):
        raise ValueError("Two links have the same key.")
    return named


def unmarked(crm: Salesforce, name: str) -> pd.DataFrame:
    """Our records that do not say yet where they come from."""
    query = (
        f"SELECT Id, {KEYS[name]} FROM {name} "
        f"WHERE {KEYS[name]} != null AND Record_Source__c = null"
    )
    rows = [(r["Id"], r[KEYS[name]]) for r in crm.query_all(query)["records"]]
    return pd.DataFrame(rows, columns=["record_id", "key"]).assign(object=name)


def mark_public(crm: Salesforce) -> pd.DataFrame:
    """Mark our unmarked records as public data, accounts before their assets."""
    done = []
    for name in CUSTOM_FIELDS:
        for row in unmarked(crm, name).itertuples():
            try:
                getattr(crm, name).update(row.record_id, SOURCE)
                result, reason = "marked", ""
            except SalesforceMalformedRequest as error:
                result, reason = "failed", str(error.content)
            done.append((name, row.key, row.record_id, result, reason))
    columns = ["object", "key", "record_id", "result", "reason"]
    return pd.DataFrame(done, columns=columns)


def save_list(table: pd.DataFrame, step: str) -> Path:
    """Keep the records of one step, for the undo, and return the file path."""
    path = INTERIM_DIR / f"migration_{step}.parquet"
    if path.exists():
        table = pd.concat([pd.read_parquet(path), table], ignore_index=True)
    table.to_parquet(path, index=False)
    return path


def report(table: pd.DataFrame) -> None:
    """Print the counts and every failure. A failure also fails the command."""
    print(table.groupby(["object", "result"]).size().to_string())
    failed = table[table["result"] == "failed"]
    for row in failed.itertuples():
        print(f"failed: {row.object} {row.key}: {row.reason}")
    if len(failed):
        sys.exit(f"{len(failed)} records failed")


def main(words: list[str]) -> None:
    """Show the plan, or carry out one of the two steps."""
    golden = pd.read_parquet(INTERIM_DIR / "golden_record.parquet")
    ready = ready_to_send(golden)
    crosswalk = load_registry_sources()["crosswalk"]
    references = build_references(ready, unit_generator_links(crosswalk))
    if words == ["mark"]:
        result = mark_public(start_crm())
        print(f"saved {save_list(result, 'mark')}")
        report(result)
    elif words == ["references"]:
        result = add_missing(start_crm(), REFERENCE, references)
        added = result[result["result"] == "created"]
        print(f"saved {save_list(added, 'references')}")
        report(result)
    else:
        marks = ready["operator_id"].nunique() + len(ready)
        print(f"would mark {marks} records as public data")
        table = pd.DataFrame(references.values())
        counts = table.groupby(["Source_System__c", "Entity__c"]).size()
        print(f"would add {len(references)} system references:")
        print(counts.to_string())
        print("example:", next(iter(references.items())))
        print("Nothing was sent.")


if __name__ == "__main__":
    main(sys.argv[1:])
