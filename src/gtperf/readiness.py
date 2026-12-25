"""Is each hour of operation fit to judge efficiency? Label it, and say why not.

Nothing is deleted: a problem hour stays in the table with its reason.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from gtperf.config import (
    FACILITIES,
    INTERIM_DIR,
    MAX_GAS_CO2,
    METER_FAULTS,
    MIN_HEAT_RATE,
    RAW_DIR,
    YEARS,
)
from gtperf.contracts import enforce_contract

# EPA column -> project standard name (see the data dictionary).
HOURLY_COLUMNS = {
    "facilityId": "epa_plant_id",
    "unitId": "epa_unit_id",
    "date": "date",
    "hour": "hour",
    "opTime": "operating_time_h",
    "grossLoad": "gross_load_mw",
    "heatInput": "heat_input_mmbtu",
    "co2Mass": "co2_short_tons",
    "noxMass": "nox_lb",
    "noxRate": "nox_rate_lb_per_mmbtu",
    "heatInputMeasureFlg": "heat_input_flag",
    "noxRateMeasureFlg": "nox_rate_flag",
}
UNIT = ["epa_plant_id", "epa_unit_id"]


def load_raw_hours() -> pd.DataFrame:
    """Every raw hour of the project plants, as EPA delivered it."""
    files = [
        RAW_DIR / f"epa/hourly/{facility_id}_{year}.parquet"
        for facility_id in FACILITIES
        for year in YEARS
    ]
    return pd.concat(map(pd.read_parquet, files), ignore_index=True)


def standard_hours(raw: pd.DataFrame) -> pd.DataFrame:
    """Standard names, in time order, with energy and heat rate added."""
    hours = raw[list(HOURLY_COLUMNS)].rename(columns=HOURLY_COLUMNS)
    hours["date"] = pd.to_datetime(hours["date"])
    hours = hours.sort_values([*UNIT, "date", "hour"], ignore_index=True)
    per_day = hours.groupby([*UNIT, "date"])["hour"].agg(["size", "nunique"])
    if not (per_day == 24).all(axis=None):
        raise ValueError("A unit has a day without exactly 24 different hours.")
    days = hours.groupby(UNIT)["date"].agg(["min", "max", "nunique"])
    if ((days["max"] - days["min"]).dt.days + 1 != days["nunique"]).any():
        raise ValueError("A unit has a missing day.")
    running = hours["operating_time_h"] > 0
    energy = (hours["gross_load_mw"] * hours["operating_time_h"]).where(running, 0.0)
    hours["gross_energy_mwh"] = energy
    fuel_kbtu = 1000 * hours["heat_input_mmbtu"]
    hours["heat_rate_btu_per_kwh"] = fuel_kbtu / energy.where(energy > 0)
    return hours


def add_state(hours: pd.DataFrame) -> pd.DataFrame:
    """Label each hour: off, starting, steady or shutting down.

    An hour is steady when it and the hours on both sides ran in full.
    """
    full = hours["operating_time_h"] == 1
    by_unit = full.groupby([hours[name] for name in UNIT])
    full_before = by_unit.shift(1, fill_value=False)
    full_after = by_unit.shift(-1, fill_value=False)
    state = np.select(
        [
            hours["operating_time_h"] == 0,
            full & full_before & full_after,
            ~full_before,
        ],
        ["off", "steady", "starting"],
        default="shutting down",
    )
    return hours.assign(state=state)


def add_issue(hours: pd.DataFrame) -> pd.DataFrame:
    """Name the first problem of each running hour; empty when there is none."""
    running = hours["operating_time_h"] > 0
    meter_fault = pd.Series(False, index=hours.index)
    for plant, unit, first, last in METER_FAULTS:
        same_unit = (hours["epa_plant_id"] == plant) & (hours["epa_unit_id"] == unit)
        meter_fault |= same_unit & hours["date"].between(first, last)
    co2_per_fuel = hours["co2_short_tons"] / hours["heat_input_mmbtu"]
    issue = np.select(
        [
            ~running,
            meter_fault,
            hours["heat_rate_btu_per_kwh"] < MIN_HEAT_RATE,
            hours["heat_input_flag"] != "Measured",
            co2_per_fuel > MAX_GAS_CO2,
        ],
        [
            "",
            "fuel meter fault",
            "impossible heat rate",
            "fuel not measured",
            "burning oil",
        ],
        default="",
    )
    return hours.assign(issue=issue)


def clean_hours(raw: pd.DataFrame) -> pd.DataFrame:
    """The clean hourly table; `fit_for_model` marks steady hours with no issue."""
    hours = add_issue(add_state(standard_hours(raw)))
    fit = (hours["state"] == "steady") & (hours["issue"] == "")
    return hours.assign(fit_for_model=fit)


def save_clean_hours(hours: pd.DataFrame) -> Path:
    """Write the clean hourly table; a broken contract stops here, before the file."""
    enforce_contract(hours)
    path = INTERIM_DIR / "unit_hours.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    hours.to_parquet(path, index=False)
    return path


if __name__ == "__main__":
    hours = clean_hours(load_raw_hours())
    issue = hours["issue"].replace("", "no issue")
    print(pd.crosstab(hours["state"], issue).to_string())
    kept = hours[hours["fit_for_model"]]
    print(kept.groupby(["epa_unit_id", kept["date"].dt.year]).size().unstack())
    print(f"saved {save_clean_hours(hours)}")
