"""Add five more demo projects, so that the dashboard has something to compare.

python -m gtperf.integration.demo_projects       shows what is missing, adds nothing
python -m gtperf.integration.demo_projects add   adds it, and links each ERP number

Every project, turbine and opportunity is SIMULATED and belongs to the demo customer.
The integration user may not add a project, so an administrator has to run this.
"""

import sys

from simple_salesforce import Salesforce

from gtperf.integration.crm import start_crm
from gtperf.integration.live_checks import (
    CUSTOMER,
    PROJECT,
    chain,
    create_step,
    reason,
    send_together,
)
from gtperf.integration.requirements_sync import link_project
from gtperf.integration.setup_crm import stop_in_production

# Unit, its project number in the simulated ERP, and the date promised to the customer.
UNITS = [
    (2, "P-1002", "2027-07-01"),
    (3, "P-1003", "2027-07-15"),
    (4, "P-1004", "2027-08-15"),
    (5, "P-1005", "2027-09-01"),
    (6, "P-1006", "2027-10-01"),
]


def number_of(crm: Salesforce, name: str) -> str | None:
    """The enterprise ID of a project, by its name."""
    query = f"SELECT Enterprise_ID__c FROM {PROJECT} WHERE Name = '{name}'"
    records = crm.query(query)["records"]
    return records[0]["Enterprise_ID__c"] if records else None


def add_projects(crm: Salesforce, save: bool) -> list[str]:
    """Add each project that is not there, and link it. One line of text for each.

    A project comes with its turbine and opportunity, or not at all. Running this again
    adds nothing twice, and repairs a link that is missing.
    """
    found = crm.query(f"SELECT Id FROM Account WHERE Name = '{CUSTOMER}'")["records"]
    if len(found) != 1:
        raise RuntimeError(f"Expected one {CUSTOMER}, found {len(found)}.")
    lines = []
    for unit, erp_number, target in UNITS:
        steps = chain(unit, target, found[0]["Id"])[1:]  # the customer is there already
        name = steps[-1][2]["Name"]
        number, state = number_of(crm, name), "already there"
        if number is None and not save:
            lines.append(f"{name}: would be added, target {target}")
            continue
        if number is None:
            answers = send_together(crm, [create_step(crm, step) for step in steps])
            errors = [reason(answer) for answer in answers if reason(answer)]
            if errors:
                raise RuntimeError(f"{name} was not added. {errors}")
            number, state = number_of(crm, name), "added"
        link = link_project(crm, erp_number, number) if save else "link not checked"
        lines.append(f"{name}: {state} as {number}, {erp_number} {link}")
    return lines


def main(words: list[str]) -> None:
    """Show or add the demo projects."""
    if words not in ([], ["add"]):
        sys.exit(__doc__)
    crm = start_crm()
    stop_in_production(crm)
    print("\n".join(add_projects(crm, save=words == ["add"])))
    if not words:
        print("Nothing was added.")


if __name__ == "__main__":
    main(sys.argv[1:])
