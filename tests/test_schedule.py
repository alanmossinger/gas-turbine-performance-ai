"""Tests for gtperf.schedule and gtperf.schedule_report."""

import pandas as pd
import pytest

from gtperf.schedule import (
    date_moves,
    due_turbines,
    follow_turbines,
    likely_range,
    share_started,
    to_number,
    to_text,
)
from gtperf.schedule_report import never_listed, split_by_stage

JAN = 2021 * 12  # January 2021
MONTHS = ["2020-12", "2021-01", "2021-02"]
END = JAN + 1


def listing(plant: int, generator: str, starts: list, mover: str = "GT") -> list[dict]:
    """One row per month; None means the generator is not on that month's list."""
    return [
        {
            "plant_id": plant,
            "generator_id": generator,
            "plant_name": f"Plant {plant}",
            "state": "TX",
            "capacity_mw": 50.0,
            "prime_mover": mover,
            "stage": "(U) Under construction" if generator == "A" else "(P) Planned",
            "start": start,
            "month": month,
        }
        for month, start in zip(MONTHS, starts, strict=True)
        if start is not None
    ]


PLANNED = pd.DataFrame(
    listing(1, "A", [JAN, JAN + 1, None])  # one month late
    + listing(1, "B", [JAN + 5, JAN + 9, JAN + 8])  # still planned
    + listing(2, "C", [JAN, None, None])  # canceled
    + listing(3, "D", [None, JAN + 2, None])  # left the list, nothing known
    + listing(613, "7GT1", [JAN + 2, None, None])  # started under plant 65978
    + listing(4, "S", [JAN, JAN, JAN], mover="ST")  # a steam turbine
)
OUTCOMES = pd.DataFrame(
    [
        (1, "A", "Operating", JAN + 1, "2021-02", "GT"),
        (65978, "7GT1", "Retired", JAN, "2021-02", "CT"),
        (9, "Z", "Operating", JAN, "2021-02", "GT"),  # never on a planned list
        (8, "Y", "Operating", JAN - 1, "2021-02", "GT"),  # before the history
        (2, "C", "Canceled or Postponed", None, "2021-02", "GT"),
        (3, "D", "Canceled or Postponed", None, "2021-01", "GT"),  # not on the last
    ],
    columns=["plant_id", "generator_id", "sheet", "start", "month", "prime_mover"],
).astype({"start": "Int64"})


def follow() -> pd.DataFrame:
    """The example turbines, by generator ID."""
    return follow_turbines(PLANNED, OUTCOMES).set_index("generator_id", drop=False)


def test_each_turbine_gets_its_real_outcome():
    assert follow()["outcome"].to_dict() == {
        "A": "started",
        "B": "still planned",
        "C": "canceled or postponed",
        "D": "outcome unknown",
        "7GT1": "started",
    }


def test_the_first_plan_is_kept_when_the_date_moves():
    turbine = follow().loc["A"]
    assert (turbine["first_plan"], turbine["last_plan"]) == (JAN, JAN + 1)
    assert turbine["started"] == JAN + 1
    assert follow()["group"].value_counts().to_dict() == {
        "On the first list": 4,
        "Added later": 1,
    }


def test_turbines_that_never_start_count_as_not_running():
    due = follow().loc[["A", "C"]]
    share = share_started(due)
    assert (share[0], share[1], share[12]) == (0, 0.5, 0.5)


def test_only_turbines_with_a_full_year_after_the_plan_are_judged():
    assert list(due_turbines(follow(), JAN + 12)["generator_id"]) == ["A", "C"]
    assert due_turbines(follow(), JAN + 11).empty


def test_the_range_treats_a_plant_as_one_choice():
    due = pd.concat([follow().loc[["A"]]] * 20 + [follow().loc[["C"]]] * 20)
    assert likely_range(due, 1) == (0, 1)  # two plants, not forty turbines


def test_date_moves_ignore_steam_turbines():
    assert sorted(date_moves(PLANNED)) == [-1, 1, 4]


def test_stage_groups_and_unlisted_turbines():
    groups = split_by_stage(follow())
    assert [len(group) for group in groups.values()] == [5, 1, 4]
    assert never_listed(follow(), OUTCOMES) == (3, 1)


@pytest.mark.parametrize("month", ["2020-12", "2021-01", "2026-11"])
def test_month_numbers_go_back_and_forth(month):
    assert to_text(int(to_number(pd.Series([month]))[0])) == month
