"""Find Florida generators whose EPA and EIA records disagree: the agent's work list."""

from pathlib import Path

import numpy as np
import pandas as pd

from gtperf.config import (
    EIA860_YEAR,
    FIRST_START_YEAR,
    INTERIM_DIR,
    MAX_CAPACITY_GAP,
    MIN_START_YEAR_GAP,
)
from gtperf.master_data import (
    EPA_COLUMNS,
    GENERATOR_KEY,
    UNIT_KEY,
    eia_generators,
    load_registry_sources,
    unit_generator_links,
)

GENERATOR_TEXT = "associatedGeneratorsAndNameplateCapacity"
CASE_COLUMNS = [
    "case_id",
    "plant_name",
    "epa_units",
    "eia_generator_id",
    "prime_mover",
    "issue",
    "epa_mw",
    "nameplate_mw",
    "capacity_gap",
    "epa_start_year",
    "eia_operating_year",
    "start_year_gap",
    "summer_capacity_mw",
    "winter_capacity_mw",
    "power_factor",
    "gas_turbine_year_gap",
]


def epa_generators(epa: pd.DataFrame) -> pd.DataFrame:
    """One row per turbine unit and generator, from text such as "2A (40), 2 (80)"."""
    turbines = epa[epa["unitType"].str.contains("turbine|combined", case=False)]
    found = turbines[GENERATOR_TEXT].str.extractall(r"([^,()]+) \(([\d.]+)\)")
    found = found.droplevel("match").set_axis(["epa_generator_id", "epa_mw"], axis=1)
    units = turbines[list(EPA_COLUMNS)].rename(columns=EPA_COLUMNS).join(found)
    started = pd.to_datetime(units["commercial_operation_date"])
    return units.assign(
        epa_generator_id=units["epa_generator_id"].str.strip(),
        epa_mw=units["epa_mw"].astype(float),
        epa_start_year=started.dt.year,
    )


def gas_turbine_year_gap(generators: pd.DataFrame, eia: pd.DataFrame) -> pd.Series:
    """Years from EPA's start year to the closest gas turbine in the same block."""
    block = ["eia_plant_id", "eia_block"]
    gas = eia[eia["prime_mover"] == "CT"].dropna(subset=["eia_block"])
    gas = gas[[*block, "eia_operating_year"]].rename(
        columns={"eia_operating_year": "gas_year"}
    )
    pairs = generators[[*GENERATOR_KEY, "eia_block", "epa_start_year"]].merge(
        gas, on=block
    )
    gap = (pairs["epa_start_year"] - pairs["gas_year"]).abs()
    closest = gap.groupby([pairs[key] for key in GENERATOR_KEY]).min()
    return closest.rename("gas_turbine_year_gap")


def compare_generators(sources: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per generator, with the EPA and EIA values side by side."""
    links = unit_generator_links(sources["crosswalk"])
    pairs = epa_generators(sources["epa"]).merge(
        links, on=[*UNIT_KEY, "epa_generator_id"]
    )
    eia = eia_generators(sources["eia"])
    pairs = pairs.merge(eia, on=GENERATOR_KEY, validate="many_to_one")
    mw_gap = (pairs["epa_mw"] - pairs["nameplate_mw"]).abs() / pairs["nameplate_mw"]
    year_gap = (pairs["epa_start_year"] - pairs["eia_operating_year"]).abs()
    pairs = pairs.assign(capacity_gap=mw_gap, start_year_gap=year_gap)
    units = pairs.groupby(GENERATOR_KEY)["epa_unit_id"].transform(", ".join)
    pairs = pairs.assign(epa_units=units)
    closest = pairs.sort_values("start_year_gap", kind="stable")
    generators = closest.drop_duplicates(GENERATOR_KEY).sort_values(GENERATOR_KEY)
    return generators.join(gas_turbine_year_gap(generators, eia), on=GENERATOR_KEY)


def unmatched_generators(sources: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """The EPA generators that the comparison cannot use, and why."""
    links = unit_generator_links(sources["crosswalk"])
    known = eia_generators(sources["eia"])[GENERATOR_KEY]
    rows = epa_generators(sources["epa"]).merge(
        links, on=[*UNIT_KEY, "epa_generator_id"], how="left"
    )
    rows = rows.merge(known, on=GENERATOR_KEY, how="left", indicator="in_eia")
    reason = np.where(
        rows["eia_generator_id"].isna(), "not in the crosswalk", "not in EIA-860"
    )
    columns = [*UNIT_KEY, "epa_generator_id", "plant_name", "epa_mw", "epa_start_year"]
    missing = rows["in_eia"] == "left_only"
    rows = rows.assign(reason=reason)
    return rows.loc[missing, [*columns, "reason"]].reset_index(drop=True)


def unusable_values(generators: pd.DataFrame) -> pd.DataFrame:
    """True where a field cannot be compared: a value is missing or impossible."""
    capacity = generators[["epa_mw", "nameplate_mw"]].astype(float)
    year = generators[["epa_start_year", "eia_operating_year"]].astype(float)
    good_capacity = np.isfinite(capacity) & (capacity > 0)
    good_year = (year >= FIRST_START_YEAR) & (year <= EIA860_YEAR)
    return pd.DataFrame(
        {
            "capacity": ~good_capacity.all(axis=1),
            "start_year": ~good_year.all(axis=1),
        }
    )


def find_exceptions(generators: pd.DataFrame) -> pd.DataFrame:
    """The generators whose two values differ, with a case ID and the reason.

    A value that cannot be compared is not a conflict. The golden record holds it back.
    """
    unusable = unusable_values(generators)
    capacity = generators["capacity_gap"] > MAX_CAPACITY_GAP
    capacity = capacity.fillna(False).astype(bool) & ~unusable["capacity"]
    year = generators["start_year_gap"] >= MIN_START_YEAR_GAP
    year = year.fillna(False).astype(bool) & ~unusable["start_year"]
    issue = pd.Series("capacity", index=generators.index)
    issue = issue.where(capacity, "start_year")
    issue = issue.mask(capacity & year, "capacity + start_year")
    plant = generators["eia_plant_id"].astype(str)
    case_id = plant + "-" + generators["eia_generator_id"]
    cases = generators.assign(case_id=case_id, issue=issue)
    return cases.loc[capacity | year, CASE_COLUMNS].reset_index(drop=True)


def save_exceptions(exceptions: pd.DataFrame) -> Path:
    """Write the work list to the interim zone and return the file path."""
    path = INTERIM_DIR / "exceptions.parquet"
    exceptions.to_parquet(path, index=False)
    return path


def save_unmatched(unmatched: pd.DataFrame) -> Path:
    """Write the EPA generators with no EIA partner and return the file path."""
    path = INTERIM_DIR / "unmatched.parquet"
    unmatched.to_parquet(path, index=False)
    return path


if __name__ == "__main__":
    sources = load_registry_sources()
    generators = compare_generators(sources)
    cases = find_exceptions(generators)
    print(cases["issue"].value_counts().to_string())
    print(f"saved {len(cases)} cases to {save_exceptions(cases)}")
    print(
        "values that cannot be compared:", int(unusable_values(generators).sum().sum())
    )
    unmatched = unmatched_generators(sources)
    print(unmatched.drop_duplicates(UNIT_KEY)["reason"].value_counts().to_string())
    print(f"saved {len(unmatched)} unmatched rows to {save_unmatched(unmatched)}")
