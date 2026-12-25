"""Tests for gtperf.planned."""

import pandas as pd
import pytest

from gtperf.planned import DATES, IDENTITY, month_number, tidy_sheet

HEADER = [*IDENTITY, "Status", *DATES["Planned"]]
ROW = ["Owner", "7", " Plant ", "TX", "GT1", "50", "Gas", "NG", "GT", "(P) x"]


def make_sheet(*rows: list[str], header: list[str] = HEADER) -> pd.DataFrame:
    """A sheet as pandas reads it: a title, an empty line, a header, rows, a note."""
    lines = [["Inventory as of March 2024"], [""], header, *rows, ["NOTES: ..."]]
    width = max(len(line) for line in lines)
    return pd.DataFrame([line + [""] * (width - len(line)) for line in lines])


def test_title_and_notes_are_dropped_and_values_are_typed():
    table = tidy_sheet(make_sheet([*ROW, "2025", "3"]), "Planned", "2024-03")
    assert len(table) == 1
    row = table.iloc[0]
    assert (row["plant_id"], row["plant_name"], row["capacity_mw"]) == (7, "Plant", 50)
    assert row["start"] == 2025 * 12 + 2


def test_a_missing_or_impossible_month_is_empty():
    years, months = pd.Series(["2025", " ", "2025"]), pd.Series(["1", "1", "13"])
    numbers = month_number(years, months)
    assert numbers[0] == 2025 * 12
    assert numbers[1:].isna().all()


def test_a_changed_or_repeated_sheet_stops_the_run():
    row = [*ROW, "2025", "3"]
    with pytest.raises(ValueError, match="listed twice"):
        tidy_sheet(make_sheet(row, row), "Planned", "2024-03")
    renamed = [name.replace("Status", "State of work") for name in HEADER]
    with pytest.raises(ValueError, match="missing Status"):
        tidy_sheet(make_sheet(row, header=renamed), "Planned", "2024-03")
    with pytest.raises(ValueError, match="no header"):
        tidy_sheet(make_sheet(row, header=[""]), "Planned", "2024-03")
