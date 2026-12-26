"""Prove in the practice org that Salesforce behaves as the master.

python -m gtperf.integration.live_checks demo         adds one invented customer chain
python -m gtperf.integration.live_checks rules        tries bad records; none is kept
python -m gtperf.integration.live_checks correction   corrects a value and loads again
python -m gtperf.integration.live_checks access       tries what the script must not do
python -m gtperf.integration.live_checks messages     sends old and wrong ERP messages

The demo chain is SIMULATED. A bad record is sent in a request that is all or nothing
and always ends with an error, so nothing stays even if a rule fails to stop it.
Results are saved in reports/stage_02_checks.csv.
"""

import sys
from datetime import UTC, datetime

import pandas as pd
from simple_salesforce import Salesforce

from gtperf.config import INTERIM_DIR, REPORTS_DIR
from gtperf.integration.crm import (
    SOURCE,
    add_missing,
    build_assets,
    ready_to_send,
    start_crm,
)
from gtperf.integration.requirements_sync import REQUIREMENT, apply_message, key_of
from gtperf.integration.setup_crm import stop_in_production
from gtperf.simulators.erp import read_outbox

RESULT_PATH = REPORTS_DIR / "stage_02_checks.csv"
COLUMNS = ["check", "case", "expected", "result", "passed", "checked_at"]
DEMO = {"Record_Source__c": "Demo"}
CUSTOMER = "DEMO-Example Power Company"
PROJECT = "Installation_Project__c"
REFERENCE = "System_Reference__c"
ACCEPTED = "accepted, then undone"
Step = tuple[str, str, dict]  # a short name, the object, its fields


def chain(
    unit: int = 1, target: str = "2027-06-01", customer: str = "@{customer.id}"
) -> list[Step]:
    """One invented customer, turbine, opportunity and installation project.

    Salesforce fills in @{customer.id} with the ID of the step named customer.
    """
    return [
        ("customer", "Account", {"Name": CUSTOMER, **DEMO}),
        (
            "turbine",
            "Asset",
            {"Name": f"DEMO-Example Unit {unit}", "AccountId": customer, **DEMO},
        ),
        (
            "opportunity",
            "Opportunity",
            {
                "Name": f"DEMO-Example Unit {unit} upgrade",
                "AccountId": customer,
                "StageName": "Closed Won",
                "CloseDate": "2026-12-01",
                **DEMO,
            },
        ),
        (
            "project",
            PROJECT,
            {
                "Name": f"DEMO-Example Unit {unit} installation",
                "Account__c": customer,
                "Opportunity__c": "@{opportunity.id}",
                "Asset__c": "@{turbine.id}",
                "Target_Date__c": target,
                "Readiness__c": "Not assessed",
            },
        ),
    ]


def send_together(crm: Salesforce, steps: list[dict]) -> list[dict]:
    """Send several steps as one request, in this order: all of them count, or none."""
    body = {
        "allOrNone": True,
        "collateSubrequests": False,  # otherwise similar steps run together, too early
        "compositeRequest": steps,
    }
    return crm.restful("composite", method="POST", json=body)["compositeResponse"]


def create_step(crm: Salesforce, step: Step) -> dict:
    """The request that creates one record."""
    name, target, fields = step
    url = f"/services/data/v{crm.sf_version}/sobjects/{target}"
    return {"method": "POST", "url": url, "referenceId": name, "body": fields}


def reason(answer: dict) -> str:
    """The error of one answer, or nothing."""
    body = answer["body"]
    return f"{body[0]['errorCode']}: {body[0]['message']}" if type(body) is list else ""


def try_and_undo(crm: Salesforce, steps: list[dict], tested: str) -> str:
    """Send the steps with a last one that must fail, and say why the tested one did.

    The last step asks for a record that has no name, so Salesforce undoes everything.
    It uses the ID of the tested record, so it cannot run before that one is accepted.
    """
    creates = steps[-1]["method"] == "POST"
    needs = f"@{{{tested}.id}}" if creates else "No name"
    last = create_step(crm, ("undo", "Account", {"Description": needs}))
    answers = {a["referenceId"]: a for a in send_together(crm, [*steps, last])}
    if any(answer["httpStatusCode"] < 300 for answer in answers.values()):
        raise RuntimeError("A test record was kept. Look for it in Salesforce.")
    failed = {n for n, a in answers.items() if "PROCESSING_HALTED" not in reason(a)}
    if failed == {"undo"} and "REQUIRED_FIELD_MISSING" in reason(answers["undo"]):
        return ACCEPTED
    if failed - {"undo"} != {tested}:
        reasons = [reason(answer) for answer in answers.values()]
        raise RuntimeError(f"Another step failed: {reasons}")
    return reason(answers[tested])


def bad_records(public_account: str) -> list[tuple[str, str, list[Step]]]:
    """Case, part of the expected message, and steps. Only the last record is wrong."""
    customer, turbine, opportunity, project = chain()
    today = datetime.now(UTC).date().isoformat()
    link = {
        "Source_System__c": "DEMO ERP",
        "Entity__c": "Account",
        "Source_Record_ID__c": "TEST-1",
        "Reference_Key__c": "DEMO ERP|Account|TEST-1",
        "Matched_By__c": "Person",
        "Status__c": "Active",
        "Valid_From__c": today,
        "Account__c": "@{customer.id}",
    }

    def wrong(step: Step, **changes: str) -> Step:
        return ("tested", step[1], step[2] | changes)

    reference = ("reference", REFERENCE, link)
    other = ("other", "Account", {"Name": "DEMO-Another Company", **DEMO})
    ending = "starts with DEMO-, and no other name does"
    return [
        ("a correct demo customer", ACCEPTED, [wrong(customer)]),
        ("a correct demo turbine", ACCEPTED, [customer, wrong(turbine)]),
        ("a correct demo opportunity", ACCEPTED, [customer, wrong(opportunity)]),
        (
            "a correct demo project",
            ACCEPTED,
            [customer, turbine, opportunity, wrong(project)],
        ),
        ("a correct reference", ACCEPTED, [customer, wrong(reference)]),
        ("demo customer without DEMO-", ending, [wrong(customer, Name="Example")]),
        (
            "public operator named DEMO-",
            ending,
            [wrong(customer, Record_Source__c="Public data")],
        ),
        (
            "demo turbine without DEMO-",
            ending,
            [customer, wrong(turbine, Name="Example")],
        ),
        (
            "demo turbine on a public operator",
            "A demo asset needs a demo account",
            [wrong(turbine, AccountId=public_account)],
        ),
        (
            "demo opportunity without DEMO-",
            ending,
            [customer, wrong(opportunity, Name="Example")],
        ),
        (
            "demo opportunity on a public operator",
            "belongs to a demo account",
            [wrong(opportunity, AccountId=public_account)],
        ),
        (
            "project on a public operator",
            "its account is a demo account",
            [
                (
                    "tested",
                    PROJECT,
                    {
                        "Name": "DEMO-Test",
                        "Account__c": public_account,
                        "Target_Date__c": today,
                        "Readiness__c": "Not assessed",
                    },
                )
            ],
        ),
        (
            "project with another customer's turbine",
            "must belong to the project's account",
            [
                customer,
                turbine,
                opportunity,
                other,
                wrong(project, Account__c="@{other.id}"),
            ],
        ),
        (
            "reference to two records",
            "Fill in one record only",
            [customer, turbine, wrong(reference, Asset__c="@{turbine.id}")],
        ),
        (
            "reference whose key says something else",
            "The key is the system, the entity and the ID",
            [customer, wrong(reference, Reference_Key__c="DEMO ERP|Account|TEST-2")],
        ),
        (
            "active reference with an end date",
            "Fill in Valid To when the link is retired",
            [customer, wrong(reference, Valid_To__c=today)],
        ),
        (
            "the same reference twice",
            "DUPLICATE_VALUE",
            [customer, reference, wrong(reference)],
        ),
    ]


def row(check: str, case: str, expected: str, result: str) -> dict:
    """One line of the result. A record ID in a message is not kept."""
    passed = expected in result
    shown = expected if passed else result
    now = datetime.now(UTC).isoformat(timespec="seconds")
    return dict(zip(COLUMNS, [check, case, expected, shown, passed, now], strict=True))


def add_demo(crm: Salesforce) -> str:
    """Add the demo chain once, all four records or none."""
    query = f"SELECT COUNT() FROM Account WHERE Name = '{CUSTOMER}'"
    if crm.query(query)["totalSize"]:
        return "already there"
    answers = send_together(crm, [create_step(crm, step) for step in chain()])
    errors = [reason(a) for a in answers if reason(a)]
    if errors:
        raise RuntimeError(f"Nothing was added. {errors}")
    return "created 4 records"


def check_rules(crm: Salesforce) -> list[dict]:
    """Try each correct and each bad record, and keep none."""
    query = f"SELECT Id FROM Account WHERE {next(iter(SOURCE))} = 'Public data' LIMIT 1"
    public_account = crm.query(query)["records"][0]["Id"]
    rows = []
    for case, expected, steps in bad_records(public_account):
        requests = [create_step(crm, step) for step in steps]
        rows.append(row("rule", case, expected, try_and_undo(crm, requests, "tested")))
    return rows


def check_correction(crm: Salesforce, golden: pd.DataFrame) -> list[dict]:
    """Correct one capacity in Salesforce, load again, compare, and put it back."""
    assets = build_assets(ready_to_send(golden))
    key = min(assets)
    query = f"SELECT Id, Capacity_MW__c FROM Asset WHERE EIA_Generator_Key__c = '{key}'"

    def now() -> float:
        return crm.query(query)["records"][0]["Capacity_MW__c"]

    record = crm.query(query)["records"][0]
    before, corrected = record["Capacity_MW__c"], record["Capacity_MW__c"] + 1
    crm.Asset.update(record["Id"], {"Capacity_MW__c": corrected})
    try:
        at_once = now()
        loaded = add_missing(crm, "Asset", assets)["result"].value_counts().to_dict()
        after = now()
    finally:
        crm.Asset.update(record["Id"], {"Capacity_MW__c": before})
    case = f"asset {key}"
    everything = str({"already there": len(assets)})
    return [
        row("correction", f"{case}: value corrected", "yes", yes(at_once, corrected)),
        row("correction", "the load ran again", everything, str(loaded)),
        row("correction", f"{case}: correction kept", "yes", yes(after, corrected)),
        row("correction", f"{case}: first value put back", "yes", yes(now(), before)),
    ]


def yes(found: float, wanted: float) -> str:
    """Say whether two values are the same."""
    return "yes" if found == wanted else f"no: {found} instead of {wanted}"


def check_access(crm: Salesforce) -> list[dict]:
    """Try to change and delete a master record. Both are undone if they work."""
    record = crm.query("SELECT Id FROM Asset WHERE Capacity_MW__c != null LIMIT 1")
    asset = record["records"][0]["Id"]
    url = f"/services/data/v{crm.sf_version}/sobjects/Asset/{asset}"
    change = {"method": "PATCH", "url": url, "body": {"Capacity_MW__c": 1}}
    delete = {"method": "DELETE", "url": url}
    return [
        row(
            "access",
            f"the script tries to {name} an asset",
            refusal,
            try_and_undo(crm, [step | {"referenceId": "tested"}], "tested"),
        )
        for name, step, refusal in (
            ("change", change, "CANNOT_INSERT_UPDATE_ACTIVATE_ENTITY"),
            ("delete", delete, "INSUFFICIENT_ACCESS"),
        )
    ]


def project_state(crm: Salesforce) -> list[tuple]:
    """Every project and requirement with its last change, to see if one was touched."""
    return [
        (name, record["Id"], record["SystemModstamp"])
        for name in (PROJECT, REQUIREMENT)
        for record in crm.query(f"SELECT Id, SystemModstamp FROM {name} ORDER BY Id")[
            "records"
        ]
    ]


def check_messages(crm: Salesforce) -> list[dict]:
    """Send ERP messages that must change nothing. The log of messages is not used.

    So Salesforce is asked each time, as if this computer had lost its log.
    """
    sent = read_outbox()
    newest = {key_of(message): message for message in sent}
    old = [m for m in sent if m["version"] < newest[key_of(m)]["version"]]
    if not old:
        raise RuntimeError("Move a part in the simulated ERP first, then send it.")
    unknown = {**old[0], "project_id": "P-9999", "order_id": "PO-9999"}
    rows = []
    for case, messages, expected in (
        ("the newest message of each part again", newest.values(), "already applied"),
        ("an older message arrives late", old[:1], "set aside: older than version"),
        ("an unknown project number", [unknown], "set aside: no project is linked"),
        (
            "all messages again, from the first to the last",
            sent,
            "already applied; set aside: older than version",
        ),
    ):
        before = project_state(crm)
        found = {": ".join(filter(None, apply_message(crm, m))) for m in messages}
        same = project_state(crm) == before
        result = "; ".join(["nothing changed" if same else "CHANGED", *sorted(found)])
        rows.append(row("messages", case, f"nothing changed; {expected}", result))
    query = f"SELECT Id FROM {PROJECT} WHERE Name LIKE 'DEMO-%' LIMIT 1"
    project = crm.query(query)["records"][0]["Id"]
    url = f"/services/data/v{crm.sf_version}/sobjects/{PROJECT}/{project}"
    change = {"method": "PATCH", "url": url, "body": {"Readiness__c": "Ready"}}
    answer = try_and_undo(crm, [change | {"referenceId": "tested"}], "tested")
    case = "the integration user sets the readiness itself"
    rows.append(row("messages", case, "CANNOT_INSERT_UPDATE_ACTIVATE_ENTITY", answer))
    return rows


def save_rows(rows: list[dict]) -> pd.DataFrame:
    """Replace the earlier results of the same check, and keep the others."""
    table = pd.DataFrame(rows, columns=COLUMNS)
    if RESULT_PATH.exists():
        old = pd.read_csv(RESULT_PATH)
        table = pd.concat([old[~old["check"].isin(table["check"])], table])
    table.to_csv(RESULT_PATH, index=False)
    return table


def main(words: list[str]) -> None:
    """Run one check. The command itself fails when a check fails."""
    if words not in (["demo"], ["rules"], ["correction"], ["access"], ["messages"]):
        sys.exit(__doc__)
    crm = start_crm()
    stop_in_production(crm)
    if words[0] == "demo":
        print(add_demo(crm))
        rows = []
    elif words[0] == "rules":
        rows = check_rules(crm)
    elif words[0] == "access":
        rows = check_access(crm)
    elif words[0] == "messages":
        rows = check_messages(crm)
    else:
        golden = pd.read_parquet(INTERIM_DIR / "golden_record.parquet")
        rows = check_correction(crm, golden)
    if rows:
        save_rows(rows)
    for line in rows:
        mark = "passed" if line["passed"] else "FAILED"
        print(f"{mark} | {line['case']} | {line['result']}")
    failed = sum(not line["passed"] for line in rows)
    if failed:
        sys.exit(f"{failed} of {len(rows)} checks failed")


if __name__ == "__main__":
    main(sys.argv[1:])
