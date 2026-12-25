"""The golden record: one trusted row per Florida generator.

It starts from EIA. A field in conflict changes only after a person approves it.
"""

from pathlib import Path

import pandas as pd

from gtperf.config import INTERIM_DIR
from gtperf.conflicts import compare_generators
from gtperf.decisions import load_decisions
from gtperf.master_data import load_registry_sources
from gtperf.resolving import load_exceptions

# Column in compare_generators -> column in the golden record.
GOLDEN_COLUMNS = {
    "case_id": "generator_key",
    "plant_name": "plant_name",
    "operator_id": "operator_id",
    "operator": "operator",
    "nameplate_mw": "capacity_mw",
    "epa_mw": "epa_capacity_mw",
    "eia_operating_year": "start_year",
    "epa_start_year": "epa_start_year",
}
# Field in conflict -> golden column and the EPA column next to it.
FIELDS = {
    "capacity": ("capacity_mw", "epa_capacity_mw"),
    "start_year": ("start_year", "epa_start_year"),
}
STATUS = {
    "A": "EIA value kept",
    "B": "EPA value used",
    "C": "both right",
    "D": "undecided",
}


def build_golden_record(
    generators: pd.DataFrame, cases: pd.DataFrame, decisions: pd.DataFrame
) -> pd.DataFrame:
    """Start from EIA, mark the conflicts, then apply the approved decisions."""
    plant = generators["eia_plant_id"].astype(str)
    keyed = generators.assign(case_id=plant + "-" + generators["eia_generator_id"])
    golden = keyed[list(GOLDEN_COLUMNS)].rename(columns=GOLDEN_COLUMNS)
    golden = golden.set_index("generator_key")
    issues = cases.set_index("case_id")["issue"].reindex(golden.index, fill_value="")
    for field in FIELDS:
        in_conflict = issues.str.contains(field)
        words = in_conflict.map({True: "in conflict", False: "no conflict"})
        golden[f"{field}_status"] = words
    approved = decisions[decisions["decision"] == "approved"]
    latest = approved.drop_duplicates(["case_id", "field"], keep="last")
    for row in latest.itertuples():
        column, epa_column = FIELDS[row.field]
        if row.answer == "B":
            golden.loc[row.case_id, column] = golden.loc[row.case_id, epa_column]
        golden.loc[row.case_id, f"{row.field}_status"] = STATUS[row.answer]
    return golden.reset_index()


def save_golden_record(golden: pd.DataFrame) -> Path:
    """Write the golden record to the interim zone and return the file path."""
    path = INTERIM_DIR / "golden_record.parquet"
    golden.to_parquet(path, index=False)
    return path


def update_golden_record() -> pd.DataFrame:
    """Rebuild the golden record from the sources and the decision log."""
    generators = compare_generators(load_registry_sources())
    golden = build_golden_record(generators, load_exceptions(), load_decisions())
    save_golden_record(golden)
    return golden


if __name__ == "__main__":
    golden = update_golden_record()
    for field in FIELDS:
        print(golden[f"{field}_status"].value_counts().to_string(), "\n")
