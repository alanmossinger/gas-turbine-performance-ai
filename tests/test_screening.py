"""Tests for gtperf.screening."""

import pandas as pd

from gtperf import screening
from gtperf.config import MIN_MEAN_HOURS, YEARS
from gtperf.screening import screen_units, screening_reason


def make_annual(
    unit_id: str, hours_by_year: dict, fuel: str = "Pipeline Natural Gas"
) -> pd.DataFrame:
    """Annual rows for one made-up unit, in the shape of the EPA annual files."""
    return pd.DataFrame(
        {
            "facilityName": "Test Plant",
            "facilityId": 1,
            "unitId": unit_id,
            "unitType": "Combustion turbine",
            "primaryFuelInfo": fuel,
            "year": list(hours_by_year),
            "countOpTime": list(hours_by_year.values()),
        }
    )


def test_reason_names_the_rule_that_failed():
    assert screening_reason(len(YEARS) - 1, MIN_MEAN_HOURS + 1).startswith(
        "dropped: reported in"
    )
    assert screening_reason(len(YEARS), MIN_MEAN_HOURS - 1).startswith("dropped: mean")
    assert screening_reason(len(YEARS), MIN_MEAN_HOURS).startswith("kept")


def test_only_busy_gas_turbines_with_every_year_are_kept():
    busy = {year: MIN_MEAN_HOURS + 100 for year in YEARS}
    annual = pd.concat(
        [
            make_annual("busy", busy),
            make_annual("quiet", {year: MIN_MEAN_HOURS - 100 for year in YEARS}),
            make_annual("gap", {year: MIN_MEAN_HOURS + 100 for year in YEARS[1:]}),
            make_annual("coal", busy, fuel="Coal"),
        ]
    )
    table = screen_units(annual)
    units = table.index.get_level_values("unitId")
    assert list(units[table["kept"]]) == ["busy"]
    assert "coal" not in units


def test_report_escapes_markdown_in_unit_ids(tmp_path, monkeypatch):
    monkeypatch.setattr(screening, "REPORTS_DIR", tmp_path)
    busy = {year: MIN_MEAN_HOURS + 100 for year in YEARS}
    table = screen_units(make_annual("**14", busy))
    text = screening.save_screening_report(table).read_text(encoding="utf-8")
    assert "| \\*\\*14 |" in text
    assert "1 of 1 units kept" in text
