"""Bring the ERP's messages to Salesforce: what a project needs, and when it arrives.

python -m gtperf.integration.requirements_sync          checks the messages, sends none
python -m gtperf.integration.requirements_sync send     sends the ones not handled yet
python -m gtperf.integration.requirements_sync replay   goes through all of them again
python -m gtperf.integration.requirements_sync link P-1001 PRJ-000001
    says once which demo project in Salesforce an ERP project number means

The integration sends facts: a date and a status. Salesforce decides what they mean for
the project. A message that cannot be used is set aside with the reason, for a person.
"""

import re
import sys
import time
from collections.abc import Callable
from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import requests
from simple_salesforce import Salesforce
from simple_salesforce.exceptions import SalesforceError

from gtperf.config import INTERIM_DIR
from gtperf.integration.crm import start_crm
from gtperf.integration.setup_crm import stop_in_production
from gtperf.simulators.erp import SOURCE_SYSTEM, read_outbox

LOG_PATH = INTERIM_DIR / "message_log.parquet"
LOG_COLUMNS = ["handled_at", "message_id", "key", "version", "result", "reason"]
REQUIREMENT = "Project_Requirement__c"
STATUSES = ["Open", "Met", "Canceled"]
TEXT_FIELDS = ["message_id", "project_id", "order_id", "description"]
PLAIN_ID = re.compile(r"[A-Za-z0-9-]{1,40}")  # also keeps quotes out of a query

APPLIED, IGNORED, ASIDE = "applied", "already applied", "set aside"
WAITING = "waiting"
# Refusals that are not the message's fault: a locked record, or a Flow that failed.
TRY_LATER = ["UNABLE_TO_LOCK_ROW", "CANNOT_EXECUTE_FLOW_TRIGGER"]
WAITS = [1, 2]  # seconds before the second and the third try


def problem_in(message: dict) -> str:
    """Why a message cannot be used, or nothing."""
    for field in TEXT_FIELDS:
        if not isinstance(message.get(field), str) or not message[field].strip():
            return f"{field} is missing"
    if message.get("source_system") != SOURCE_SYSTEM:
        return "unknown source system"
    for field in ("project_id", "order_id"):
        if not PLAIN_ID.fullmatch(message[field]):
            return f"{field} has characters that an ID cannot have"
    for field in ("line", "version"):
        if type(message.get(field)) is not int or message[field] < 1:
            return f"{field} is not a positive whole number"
    if message.get("status") not in STATUSES:
        return "unknown status"
    try:
        date.fromisoformat(message.get("expected_date"))
    except (TypeError, ValueError):
        return "expected_date is not a date"
    return ""


def key_of(message: dict) -> str:
    """The unique key of the requirement, the same for every version of it."""
    return f"{SOURCE_SYSTEM}|{message['order_id']}-{message['line']}"


def find_project(crm: Salesforce, project_id: str) -> str | None:
    """The Salesforce project that the ERP's own project number means."""
    key = f"{SOURCE_SYSTEM}|Project|{project_id}"
    query = (
        "SELECT Installation_Project__c FROM System_Reference__c "
        f"WHERE Reference_Key__c = '{key}' AND Status__c = 'Active'"
    )
    records = crm.query(query)["records"]
    return records[0]["Installation_Project__c"] if records else None


def link_project(crm: Salesforce, project_id: str, enterprise_id: str) -> str:
    """Add the link between an ERP project number and a demo project, once."""
    if not (PLAIN_ID.fullmatch(project_id) and PLAIN_ID.fullmatch(enterprise_id)):
        raise ValueError("An ID has only letters, digits and hyphens.")
    query = (
        "SELECT Id, Name FROM Installation_Project__c "
        f"WHERE Enterprise_ID__c = '{enterprise_id}'"
    )
    found = crm.query(query)["records"]
    if not found or not found[0]["Name"].startswith("DEMO-"):
        raise ValueError(f"{enterprise_id} is not a demo project.")
    there = find_project(crm, project_id)
    if there == found[0]["Id"]:
        return "already linked"
    if there:
        raise ValueError(f"{project_id} is linked to another project.")
    crm.System_Reference__c.create(
        {
            "Reference_Key__c": f"{SOURCE_SYSTEM}|Project|{project_id}",
            "Source_System__c": SOURCE_SYSTEM,
            "Entity__c": "Project",
            "Source_Record_ID__c": project_id,
            "Installation_Project__c": found[0]["Id"],
            "Matched_By__c": "Person",
            "Status__c": "Active",
            "Valid_From__c": date.today().isoformat(),
        }
    )
    return "linked"


def find_requirement(crm: Salesforce, key: str) -> dict | None:
    """The requirement as Salesforce holds it now."""
    query = (
        "SELECT Id, Installation_Project__c, Expected_Date__c, Status__c, "
        f"Source_Version__c FROM {REQUIREMENT} WHERE Requirement_Key__c = '{key}'"
    )
    records = crm.query(query)["records"]
    return records[0] if records else None


def apply_message(crm: Salesforce, message: dict) -> tuple[str, str]:
    """Compare one message with Salesforce and write it if it is newer."""
    project = find_project(crm, message["project_id"])
    if project is None:
        return ASIDE, f"no project is linked to {message['project_id']}"
    key = key_of(message)
    facts = {
        "Expected_Date__c": message["expected_date"],
        "Status__c": message["status"],
        "Source_Version__c": message["version"],
    }
    there = find_requirement(crm, key)
    if there:
        if there["Installation_Project__c"] != project:
            return ASIDE, "the requirement belongs to another project"
        if message["version"] < there["Source_Version__c"]:
            return ASIDE, f"older than version {there['Source_Version__c']:g}"
        if message["version"] == there["Source_Version__c"]:
            same = all(there[field] == value for field, value in facts.items())
            return (IGNORED, "") if same else (ASIDE, "same version, other content")
    table = getattr(crm, REQUIREMENT)
    try:
        if there:
            table.update(there["Id"], facts)
        else:
            new = {
                "Requirement_Key__c": key,
                "Installation_Project__c": project,
                "Type__c": "Part",
                "Description__c": message["description"],
            }
            table.create(new | facts)
    except SalesforceError as error:
        if not_the_message(error) or error.status != 400:
            raise
        return ASIDE, f"Salesforce refused it: {error.content}"
    return APPLIED, ""


def not_the_message(error: SalesforceError) -> bool:
    """Whether the same message can succeed later: Salesforce is down or busy."""
    busy = any(code in str(error.content) for code in TRY_LATER)
    return error.status >= 500 or busy


def try_again(crm: Salesforce, message: dict, sleep: Callable) -> tuple[str, str]:
    """Apply a message, and try again if Salesforce does not answer.

    Every try reads Salesforce first. If only the answer was lost, the next try sees that
    the message is there already and does not write it twice.
    """
    for wait in [*WAITS, None]:
        try:
            return apply_message(crm, message)
        except (requests.ConnectionError, requests.Timeout) as error:
            reason = type(error).__name__
        except SalesforceError as error:
            if not not_the_message(error):
                raise  # the setup or the access is wrong; a person has to fix it
            reason = f"Salesforce answered {error.status}: {error.content}"
        if wait is not None:
            sleep(wait)
    return WAITING, reason


def load_log() -> pd.DataFrame:
    """What happened to each message so far; empty before the first run."""
    if not LOG_PATH.exists():
        return pd.DataFrame(columns=LOG_COLUMNS)
    return pd.read_parquet(LOG_PATH)


def save_log(log: pd.DataFrame) -> Path:
    """Write the log and return the file path."""
    log.to_parquet(LOG_PATH, index=False)
    return LOG_PATH


def handle_messages(
    crm: Salesforce,
    messages: list[dict],
    replay: bool = False,
    sleep: Callable = time.sleep,
) -> pd.DataFrame:
    """Handle the messages in order, log each one, and return the new log lines."""
    log = load_log()
    applied = set(log.loc[log["result"].isin([APPLIED, IGNORED]), "message_id"])
    finished = set(log.loc[log["result"] != WAITING, "message_id"])
    lines = []
    for message in messages:
        name = str(message.get("message_id"))
        if name in finished and not replay:
            continue
        problem = problem_in(message)
        if problem:
            result, reason = ASIDE, problem
        elif name in applied:
            result, reason = IGNORED, ""
        else:
            result, reason = try_again(crm, message, sleep)
        now = datetime.now(UTC).isoformat(timespec="milliseconds")
        key = "" if problem else key_of(message)
        version = str(message.get("version"))
        line = dict(
            zip(LOG_COLUMNS, [now, name, key, version, result, reason], strict=True)
        )
        lines.append(line)
        # Saved after each message, so a stop in the middle loses nothing.
        log = pd.concat([log, pd.DataFrame([line])], ignore_index=True)
        save_log(log)
        if result == WAITING:
            break  # Salesforce is down; the rest keeps its order and waits too
        if result in (APPLIED, IGNORED):
            applied.add(name)
    return pd.DataFrame(lines, columns=LOG_COLUMNS)


def main(words: list[str]) -> None:
    """Check, send or replay the messages of the simulated ERP, or link a project."""
    if len(words) == 3 and words[0] == "link":
        crm = start_crm()
        stop_in_production(crm)
        print(f"{words[1]} and {words[2]}: {link_project(crm, *words[1:])}")
        return
    if words not in ([], ["send"], ["replay"]):
        sys.exit(__doc__)
    messages = read_outbox()
    if not words:
        for message in messages:
            problem = problem_in(message) or "can be sent"
            print(f"{message.get('message_id')}: {problem}")
        print(f"{len(messages)} messages. Nothing was sent.")
    else:
        crm = start_crm()
        stop_in_production(crm)
        done = handle_messages(crm, messages, replay=words[0] == "replay")
        for line in done.itertuples():
            print(f"{line.message_id}: {line.result} {line.reason}".rstrip())
        print(done["result"].value_counts().to_string() if len(done) else "nothing new")
        left = int(done["result"].isin([ASIDE, WAITING]).sum())
        if left:
            sys.exit(f"{left} messages were set aside or are waiting")


if __name__ == "__main__":
    main(sys.argv[1:])
