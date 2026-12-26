"""Measure how long a late part takes to block its project in Salesforce.

python -m gtperf.integration.timing        says what it would do, changes nothing
python -m gtperf.integration.timing run    measures 20 times in the practice org

One SIMULATED part is moved past the target date of its demo project and back again. The
clock starts before the ERP saves the new date, and stops when Salesforce is read again
and says Blocked. The Flow creates the task in the same save, so the task is there too.
The time until somebody starts the integration is not in it.
"""

import sys
import time
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
from simple_salesforce import Salesforce

from gtperf.config import REPORTS_DIR
from gtperf.integration.crm import start_crm
from gtperf.integration.live_checks import PROJECT
from gtperf.integration.requirements_sync import (
    APPLIED,
    find_project,
    handle_messages,
)
from gtperf.integration.setup_crm import stop_in_production
from gtperf.simulators.erp import change_line, read_lines, read_outbox

TIMING_PATH = REPORTS_DIR / "late_part_timing.csv"
ORDER, LINE = "PO-1006", 10  # the part that is moved: Unit 6, target 1 October 2027
LATE = "2027-10-21"
REPEATS = 20
BEFORE, AFTER = "Not assessed", "Blocked"


def readiness(crm: Salesforce, project: str) -> str:
    """What Salesforce says about the project now."""
    query = f"SELECT Readiness__c FROM {PROJECT} WHERE Id = '{project}'"
    return crm.query(query)["records"][0]["Readiness__c"]


def move_part(crm: Salesforce, project: str, day: str, wanted: str) -> float:
    """Give the part a new date, send it, and return the seconds until it is visible."""
    start = time.perf_counter()
    change_line(ORDER, LINE, expected=day)
    done = handle_messages(crm, read_outbox())
    found = readiness(crm, project)
    seconds = time.perf_counter() - start
    results = done["result"].tolist()
    if results != [APPLIED] or found != wanted:
        raise RuntimeError(f"Expected {wanted}, found {found}. Messages: {results}")
    return seconds


def measure(crm: Salesforce, repeats: int = REPEATS) -> pd.DataFrame:
    """Move the part past the target date and back, and time each late move.

    It starts only from the normal state, and puts the first date back even if it stops
    in the middle.
    """
    line = next(
        (x for x in read_lines() if (x["order_id"], x["line"]) == (ORDER, LINE)), None
    )
    if line is None:
        raise RuntimeError(f"The simulated ERP has no {ORDER} {LINE}.")
    if line["expected_date"] >= LATE or line["status"] != "Open":
        raise RuntimeError(f"{ORDER} {LINE} is not open and on time.")
    project = find_project(crm, line["project_id"])
    if project is None or readiness(crm, project) != BEFORE:
        raise RuntimeError(f"The project of {ORDER} has to be linked and {BEFORE}.")
    first_date, rows, is_late = line["expected_date"], [], False
    try:
        for number in range(1, repeats + 1):
            is_late = True
            seconds = move_part(crm, project, LATE, AFTER)
            rows.append(
                {
                    "repeat": number,
                    "seconds": round(seconds, 3),
                    "measured_at": datetime.now(UTC).isoformat(timespec="seconds"),
                }
            )
            move_part(crm, project, first_date, BEFORE)
            is_late = False
    finally:
        if is_late:
            change_line(ORDER, LINE, expected=first_date)
            handle_messages(crm, read_outbox())
    return pd.DataFrame(rows)


def save_timing(table: pd.DataFrame) -> Path:
    """Write the measured times and return the file path."""
    table.to_csv(TIMING_PATH, index=False)
    return TIMING_PATH


def summary(table: pd.DataFrame) -> str:
    """The middle and the slowest value, and how many were measured."""
    seconds = table["seconds"]
    return (
        f"{len(table)} late parts, each one blocked its project. From the ERP's change "
        f"to Blocked: {seconds.median():.1f} seconds in the middle, "
        f"{seconds.max():.1f} at the slowest."
    )


def main(words: list[str]) -> None:
    """Say what would happen, or measure and save it."""
    if words not in ([], ["run"]):
        sys.exit(__doc__)
    if not words:
        print(f"Would move {ORDER} {LINE} to {LATE} and back, {REPEATS} times.")
        print(f"That sends {2 * REPEATS} messages and leaves {REPEATS} closed tasks.")
        print("Nothing was changed.")
        return
    crm = start_crm()
    stop_in_production(crm)
    table = measure(crm)
    save_timing(table)
    print(summary(table))


if __name__ == "__main__":
    main(sys.argv[1:])
