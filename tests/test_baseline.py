"""Tests for the numbers in the evidence ledger."""

import pandas as pd

from gtperf.baseline import conflict_counts
from gtperf.config import REPORTS_DIR
from gtperf.conflicts import CASE_COLUMNS


def test_each_step_of_the_conflict_work_is_counted_once():
    generators = pd.DataFrame(0.0, index=range(4), columns=CASE_COLUMNS)
    generators[["epa_mw", "nameplate_mw"]] = 100.0
    generators[["epa_start_year", "eia_operating_year"]] = 2001
    generators.loc[3, "epa_mw"] = None
    generators["eia_plant_id"] = 1
    generators["eia_generator_id"] = ["A", "B", "C", "D"]
    generators["capacity_gap"] = [0.5, 0.5, 0.0, None]
    generators["start_year_gap"] = [9, 0, 0, 0]
    columns = ["case_id", "field", "run_id", "status"]
    queue = pd.DataFrame(
        [
            ("1-A", "capacity", "rule 1", "approved"),
            ("1-A", "start_year", "1-A 09:00", "replaced"),
            ("1-A", "start_year", "1-A 10:00", "approved"),
        ],
        columns=columns,
    )
    decisions = queue.iloc[[0, 2]].assign(
        decision="approved", answer=["C", "D"], corrected_answer=""
    )
    counts = conflict_counts(generators, queue, decisions)
    assert counts["Generators with a conflict"] == (2, 4)
    assert counts["Generators with a value that cannot be used"] == (1, 4)
    assert counts["Fields in conflict"] == (3, 8)
    assert counts["Conflicts answered by a rule"] == (1, 3)
    assert counts["Conflicts studied by the agent"] == (1, 2)
    assert counts["Conflicts not studied yet"] == (1, 3)
    assert counts["Conflicts settled by a person"] == (1, 3)
    assert counts["Conflicts a person left undecided"] == (1, 3)


def test_every_ledger_row_says_what_kind_of_evidence_it_is():
    ledger = pd.read_csv(REPORTS_DIR / "evidence_ledger.csv", keep_default_na=False)
    kinds = {"PUBLIC-OBSERVED", "LIVE-PRACTICE-ORG", "SIMULATED", "MOCK-TESTED"}
    assert set(ledger["evidence"]) <= kinds
    assert (ledger[["metric", "value", "source"]] != "").all(axis=None)
    assert ledger["metric"].is_unique
