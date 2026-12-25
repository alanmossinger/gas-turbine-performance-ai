"""The data contract: what the clean hourly table must look like before it is saved."""

import pandas as pd
import pandera.pandas as pa

from gtperf.config import MAX_HEAT_RATE, MAX_LOAD_MW, MIN_HEAT_RATE

STATES = ["off", "starting", "steady", "shutting down"]
ISSUES = [
    "",
    "fuel meter fault",
    "impossible heat rate",
    "fuel not measured",
    "burning oil",
]
FLAGS = ["Measured", "Substitute", "Measured and Substitute"]


def amount() -> pa.Column:
    """A measured amount: never negative, and empty when the unit is off."""
    return pa.Column(float, pa.Check.ge(0), nullable=True)


def measured_only_while_running(hours: pd.DataFrame) -> pd.Series:
    """Load and fuel are filled in when the unit ran, and empty when it was off."""
    running = hours["operating_time_h"] > 0
    measured = hours[["gross_load_mw", "heat_input_mmbtu"]].notna()
    return measured.eq(running, axis=0).all(axis=1)


def fit_means_steady_without_issue(hours: pd.DataFrame) -> pd.Series:
    """`fit_for_model` agrees with the state and the issue of the hour."""
    fit = (hours["state"] == "steady") & (hours["issue"] == "")
    return hours["fit_for_model"] == fit


def fit_hours_have_a_believable_heat_rate(hours: pd.DataFrame) -> pd.Series:
    """Only the hours a model will use must be inside the heat rate limits."""
    heat_rate = hours["heat_rate_btu_per_kwh"]
    return ~hours["fit_for_model"] | heat_rate.between(MIN_HEAT_RATE, MAX_HEAT_RATE)


HOURLY_CONTRACT = pa.DataFrameSchema(
    {
        "epa_plant_id": pa.Column(int),
        "epa_unit_id": pa.Column(str),
        "date": pa.Column("datetime64[us]"),
        "hour": pa.Column(int, pa.Check.in_range(0, 23)),
        "operating_time_h": pa.Column(float, pa.Check.in_range(0, 1)),
        "gross_load_mw": pa.Column(
            float, pa.Check.in_range(0, MAX_LOAD_MW), nullable=True
        ),
        "heat_input_mmbtu": amount(),
        "co2_short_tons": amount(),
        "nox_lb": amount(),
        "nox_rate_lb_per_mmbtu": amount(),
        "heat_input_flag": pa.Column(str, pa.Check.isin(FLAGS), nullable=True),
        "nox_rate_flag": pa.Column(str, pa.Check.isin(FLAGS), nullable=True),
        "gross_energy_mwh": pa.Column(float, pa.Check.in_range(0, MAX_LOAD_MW)),
        "heat_rate_btu_per_kwh": amount(),
        "state": pa.Column(str, pa.Check.isin(STATES)),
        "issue": pa.Column(str, pa.Check.isin(ISSUES)),
        "fit_for_model": pa.Column(bool),
    },
    checks=[
        pa.Check(measured_only_while_running),
        pa.Check(fit_means_steady_without_issue),
        pa.Check(fit_hours_have_a_believable_heat_rate),
    ],
    unique=["epa_plant_id", "epa_unit_id", "date", "hour"],
    strict=True,  # a column that is not in the contract is an error too
)


def enforce_contract(hours: pd.DataFrame) -> None:
    """Stop with a list of every broken rule; do nothing when all are kept."""
    HOURLY_CONTRACT.validate(hours, lazy=True)
