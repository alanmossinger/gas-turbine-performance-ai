"""Tests for the hour labels and the reasons an hour is not fit for a model."""

import pandas as pd
import pytest

from gtperf import readiness
from gtperf.readiness import clean_hours


def make_raw(running: dict[int, float], days: int = 1, **changes) -> pd.DataFrame:
    """One unit; `running` maps an hour number to the part of it the unit ran."""
    raw = pd.DataFrame({"n": range(24 * days)})
    raw["facilityId"] = 1
    raw["unitId"] = "GT1"
    first = pd.Timestamp("2023-01-07")
    raw["date"] = (first + pd.to_timedelta(raw["n"] // 24, "D")).dt.strftime("%Y-%m-%d")
    raw["hour"] = raw["n"] % 24
    raw["opTime"] = raw["n"].map(running).fillna(0.0)
    on = raw["opTime"] > 0
    raw["grossLoad"] = pd.Series(100.0, index=raw.index).where(on)
    raw["heatInput"] = (raw["opTime"] * 1000).where(on)
    raw["co2Mass"] = raw["heatInput"] * 0.0594
    raw["noxMass"] = 1.0
    raw["noxRate"] = 0.03
    raw["heatInputMeasureFlg"] = "Measured"
    raw["noxRateMeasureFlg"] = "Measured"
    for column, value in changes.items():
        raw.loc[on, column] = value
    return raw.drop(columns="n")


RUN = {5: 0.5, 6: 1.0, 7: 1.0, 8: 1.0, 9: 1.0, 10: 0.4}


def test_a_run_goes_from_starting_to_steady_to_shutting_down():
    state = clean_hours(make_raw(RUN))["state"]
    assert state[4:12].tolist() == [
        "off",
        "starting",
        "starting",
        "steady",
        "steady",
        "shutting down",
        "shutting down",
        "off",
    ]


def test_a_run_over_midnight_stays_steady():
    hours = clean_hours(make_raw(dict.fromkeys(range(20, 29), 1.0), days=2))
    assert (hours["state"][21:28] == "steady").all()


def test_the_state_of_one_unit_does_not_touch_the_next_unit():
    first = make_raw(dict.fromkeys(range(20, 24), 1.0))
    second = make_raw(dict.fromkeys(range(4), 1.0)).assign(unitId="GT2")
    hours = clean_hours(pd.concat([second, first]))
    assert hours["state"][23] == "shutting down"
    assert hours["state"][24] == "starting"


def test_heat_rate_uses_only_the_part_of_the_hour_that_ran():
    hours = clean_hours(make_raw(RUN))
    assert hours["gross_energy_mwh"][5] == 50
    assert hours["heat_rate_btu_per_kwh"][5] == 10_000
    assert hours["gross_energy_mwh"][0] == 0


@pytest.mark.parametrize(
    ("changes", "issue"),
    [
        ({}, ""),
        ({"heatInput": 650.0}, "impossible heat rate"),
        ({"heatInputMeasureFlg": "Substitute"}, "fuel not measured"),
        ({"co2Mass": 81.0}, "burning oil"),
    ],
)
def test_only_a_steady_hour_without_an_issue_is_fit(changes, issue):
    hours = clean_hours(make_raw(RUN, **changes))
    assert hours["issue"][7] == issue
    assert hours["fit_for_model"].sum() == (2 if issue == "" else 0)
    assert len(hours) == 24  # nothing is deleted


def test_a_known_meter_fault_covers_its_first_and_last_day(monkeypatch):
    fault = (1, "GT1", "2023-01-08", "2023-01-09")
    monkeypatch.setattr(readiness, "METER_FAULTS", [fault])
    hours = clean_hours(make_raw(dict.fromkeys(range(96), 1.0), days=4))
    found = hours[hours["issue"] == "fuel meter fault"]["date"].dt.day.unique()
    assert found.tolist() == [8, 9]


def test_a_repeated_hour_or_a_missing_day_stops_the_build():
    raw = make_raw(RUN, days=3)
    with pytest.raises(ValueError, match="24"):
        clean_hours(pd.concat([raw, raw.head(1)]))
    with pytest.raises(ValueError, match="missing day"):
        clean_hours(raw[raw["date"] != "2023-01-08"])
