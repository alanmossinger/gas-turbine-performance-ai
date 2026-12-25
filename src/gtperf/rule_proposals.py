"""Send the rules' answers to the review queue: a person approves these too."""

from datetime import UTC, datetime

import pandas as pd

from gtperf.agent.review_queue import (
    QUEUE_LOCK,
    WAITING,
    add_to_queue,
    load_queue,
)
from gtperf.resolving import apply_rules, load_exceptions

RULE_RUN = "rule "  # a run ID that starts like this did not come from the agent


def explain_mva(case: pd.Series) -> tuple[str, str]:
    """The reason and the calculation when EPA's value is MVA."""
    epa, factor, nameplate = case[["epa_mw", "power_factor", "nameplate_mw"]]
    in_mw = f"{epa * factor:.1f}"
    gap = abs(epa * factor - nameplate) / nameplate
    match = "equals" if in_mw == f"{nameplate:.1f}" else f"is within {gap:.1%} of"
    reason = (
        f"EPA's {epa} times EIA's power factor of {factor} is {in_mw}, which {match} "
        f"EIA's nameplate of {nameplate} MW. EPA's value is most likely MVA in a "
        "field meant for MW, so EIA's value is kept."
    )
    return reason, f"{epa} * {factor} = {in_mw}"


def explain_two_dates(case: pd.Series) -> tuple[str, str]:
    """The reason when EPA's year belongs to the gas turbines; nothing to calculate."""
    gap = int(case["gas_turbine_year_gap"])
    closest = "the same year as" if gap == 0 else f"within {gap} year of"
    reason = (
        f"This is a steam turbine. EPA's {case['epa_start_year']} is {closest} a gas "
        f"turbine in the same block, and EIA's {case['eia_operating_year']} is for the "
        "steam turbine itself. The two years describe different machines."
    )
    return reason, ""


EXPLAIN = {"MVA, not MW": explain_mva, "two turbines, two dates": explain_two_dates}


def propose_rule_answers(cases: pd.DataFrame) -> int:
    """Add each rule answer to the queue once, and return how many were added."""
    answers = apply_rules(cases)
    answers = answers[answers["answer"] != "D"]
    by_id = cases.set_index("case_id")
    added = 0
    with QUEUE_LOCK:
        queue = load_queue()
        done = set(zip(queue["run_id"], queue["field"], strict=True))
        for row in answers.itertuples():
            run_id = RULE_RUN + row.case_id
            if (run_id, row.field) in done:
                continue
            reason, calculation = EXPLAIN[row.rule](by_id.loc[row.case_id])
            add_to_queue(
                {
                    "run_id": run_id,
                    "time": datetime.now(UTC).isoformat(timespec="seconds"),
                    "case_id": row.case_id,
                    "field": row.field,
                    "answer": row.answer,
                    "reason": reason,
                    "calculations": calculation,
                    "quotes": "",
                    "status": WAITING,
                }
            )
            added += 1
    return added


if __name__ == "__main__":
    print(f"added {propose_rule_answers(load_exceptions())} rule answers to the queue")
