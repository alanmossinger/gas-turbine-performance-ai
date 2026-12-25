"""Tests for the data contract, the readiness checks, and the report."""

import pandas as pd
import pandera.pandas as pa
import pytest
from test_readiness import RUN, make_raw

from gtperf import readiness, readiness_report
from gtperf.contracts import HOURLY_CONTRACT, ISSUES, STATES, enforce_contract
from gtperf.readiness import clean_hours, save_clean_hours
from gtperf.readiness_report import (
    check_all,
    clock_change_days,
    daily_gap,
    write_report,
)

STEADY = dict.fromkeys(range(72), 1.0)


@pytest.fixture(autouse=True)
def three_day_project(monkeypatch):
    """The project period is the three days of the test data."""
    monkeypatch.setattr(readiness_report, "YEARS", range(2023, 2024))
    monkeypatch.setattr(readiness_report, "FIRST_DAY", "2023-01-07")
    monkeypatch.setattr(readiness_report, "LAST_DAY", "2023-01-09")


def totals(hours: pd.DataFrame) -> pd.DataFrame:
    """Yearly totals as EPA would report them for these hours."""
    return pd.DataFrame(
        {
            "facilityId": [1],
            "unitId": ["GT1"],
            "year": [2023],
            "sumOpTime": [hours["operating_time_h"].sum()],
            "grossLoad": [hours["gross_energy_mwh"].sum()],
            "heatInput": [hours["heat_input_mmbtu"].sum()],
        }
    )


def failed(hours: pd.DataFrame, annual: pd.DataFrame) -> list[str]:
    """The names of the checks that did not pass."""
    checks = check_all(hours, annual)
    return checks.loc[~checks["passed"], "check"].tolist()


def test_the_contract_accepts_the_clean_table():
    enforce_contract(clean_hours(make_raw(RUN)))


@pytest.mark.parametrize(
    ("column", "value"),
    [
        ("operating_time_h", 1.5),
        ("gross_load_mw", -1.0),
        ("gross_load_mw", 900.0),
        ("gross_load_mw", None),
        ("hour", 24),
        ("hour", 8),  # hour 8 is already there
        ("state", "running"),
        ("issue", "strange"),
        ("fit_for_model", False),
        ("heat_rate_btu_per_kwh", 3000.0),
    ],
)
def test_the_contract_rejects_one_wrong_value(column, value):
    hours = clean_hours(make_raw(RUN))
    hours.loc[7, column] = value
    with pytest.raises(pa.errors.SchemaErrors):
        enforce_contract(hours)


def test_the_contract_rejects_a_missing_or_unknown_column():
    hours = clean_hours(make_raw(RUN))
    for broken in (hours.drop(columns="nox_lb"), hours.assign(extra=1)):
        with pytest.raises(pa.errors.SchemaErrors):
            enforce_contract(broken)


def test_a_broken_contract_leaves_the_old_file_alone(tmp_path, monkeypatch):
    monkeypatch.setattr(readiness, "INTERIM_DIR", tmp_path)
    good = clean_hours(make_raw(RUN))
    path = save_clean_hours(good)
    before = path.read_bytes()
    with pytest.raises(pa.errors.SchemaErrors):
        save_clean_hours(good.assign(operating_time_h=2.0))
    assert path.read_bytes() == before


def test_the_data_dictionary_lists_the_contract():
    from test_data_dictionary import TEXT

    names = [*HOURLY_CONTRACT.columns, *STATES, *filter(None, ISSUES)]
    assert [name for name in names if f"`{name}`" not in TEXT] == []


def test_good_data_passes_every_check():
    hours = clean_hours(make_raw(STEADY, days=3))
    assert failed(hours, totals(hours)) == []


def test_filled_in_fuel_readings_fail_the_accuracy_check():
    raw = make_raw(STEADY, days=3)
    raw.loc[:9, "heatInputMeasureFlg"] = "Substitute"
    hours = clean_hours(raw)
    assert failed(hours, totals(hours)) == ["Fuel was measured, not filled in by EPA"]


def test_a_total_that_differs_from_epa_fails():
    hours = clean_hours(make_raw(STEADY, days=3))
    annual = totals(hours).assign(heatInput=1.0)
    assert failed(hours, annual) == ["Yearly totals match EPA's own"]


def test_missing_data_at_the_end_fails():
    hours = clean_hours(make_raw(STEADY, days=3))
    short = hours[hours["date"] < "2023-01-09"]
    names = ["Every hour is there", "Data reaches 2023-01-09"]
    assert failed(short, totals(short)) == names


def test_a_new_day_below_normal_is_found_and_a_known_fault_is_not():
    raw = make_raw(STEADY, days=3)
    raw.loc[raw["date"] == "2023-01-08", "heatInput"] = 900.0  # 10% low, still possible
    hours = clean_hours(raw)
    name = "No other day is over 5% below its normal heat rate"
    assert failed(hours, totals(hours)) == [name]
    assert daily_gap(hours)["gap"].round(3).tolist() == [0, -0.1, 0]
    faulty = hours["date"].dt.day == 8
    known = hours.assign(issue=hours["issue"].mask(faulty, "fuel meter fault"))
    known["fit_for_model"] &= known["issue"] == ""
    assert name not in failed(known, totals(known))


def test_clocks_change_twice_a_year(monkeypatch):
    monkeypatch.setattr(readiness_report, "FIRST_DAY", "2023-01-01")
    monkeypatch.setattr(readiness_report, "LAST_DAY", "2023-12-31")
    assert clock_change_days().strftime("%m-%d").tolist() == ["03-12", "11-05"]


def test_the_report_gives_the_answer_and_the_shortage_of_hours():
    hours = clean_hours(make_raw(STEADY, days=3))
    text = write_report(hours, check_all(hours, totals(hours)))
    assert "**Fit for modeling, with the limits below.**" in text
    assert "below the target of 1,500 a year: unit GT1 has 70" in text
    bad = write_report(hours, check_all(hours, totals(hours).assign(heatInput=1.0)))
    assert "**Not fit for modeling yet.** 1 checks failed." in bad
    assert "**FAIL**" in bad
