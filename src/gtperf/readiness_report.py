"""Is the hourly data fit for modeling? python -m gtperf.readiness_report

Writes reports/readiness.md with a result per check and unit, and one figure.
"""

import math
from pathlib import Path

import matplotlib.dates as mdates
import pandas as pd
from matplotlib.figure import Figure

from gtperf.config import (
    FACILITIES,
    INTERIM_DIR,
    MAX_DAILY_GAP,
    MIN_HEAT_RATE,
    MIN_STEADY_HOURS,
    RAW_DIR,
    REPORTS_DIR,
    STATE,
    TIME_ZONE,
    YEARS,
)
from gtperf.plots import BLUE, ORANGE, SOFT_TEXT, new_figure, save_figure

UNIT = ["epa_plant_id", "epa_unit_id"]
FAULT = "fuel meter fault"
FIRST_DAY, LAST_DAY = f"{YEARS[0]}-01-01", f"{YEARS[-1]}-12-31"


def load_report_sources() -> tuple[pd.DataFrame, pd.DataFrame]:
    """The clean hourly table, and EPA's own yearly totals for the same units."""
    hours = pd.read_parquet(INTERIM_DIR / "unit_hours.parquet")
    files = [RAW_DIR / f"epa/annual/{STATE}_{year}.parquet" for year in YEARS]
    annual = pd.concat(map(pd.read_parquet, files), ignore_index=True)
    return hours, annual[annual["facilityId"].isin(FACILITIES)]


def daily_gap(hours: pd.DataFrame) -> pd.DataFrame:
    """How far each day's steady heat rate is from the unit's normal at that load.

    Normal is the median of the unit's usable hours in the same 10 MW band.
    """
    steady = hours[hours["state"] == "steady"]
    steady = steady.assign(band=steady["gross_load_mw"] // 10)
    band = [*UNIT, "band"]
    usable = steady[steady["fit_for_model"]].groupby(band)["heat_rate_btu_per_kwh"]
    steady = steady.join(usable.median().rename("normal"), on=band)
    steady["gap"] = steady["heat_rate_btu_per_kwh"] / steady["normal"] - 1
    steady["known_fault"] = steady["issue"] == FAULT
    days = steady.groupby([*UNIT, "date"], as_index=False)
    return days.agg(gap=("gap", "median"), known_fault=("known_fault", "any"))


def clock_change_days() -> pd.DatetimeIndex:
    """The days with 23 or 25 hours on a wall clock."""
    end = pd.Timestamp(LAST_DAY) + pd.Timedelta(days=1)
    days = pd.date_range(FIRST_DAY, end, tz=TIME_ZONE)
    length = days[1:].tz_convert("UTC") - days[:-1].tz_convert("UTC")
    return days[:-1][length != pd.Timedelta(hours=24)].tz_localize(None)


def check_unit(hours: pd.DataFrame, annual: pd.DataFrame) -> pd.DataFrame:
    """Every check for one unit: how many passed, of how many, and the limit."""
    running = hours[hours["operating_time_h"] > 0]
    off = hours[hours["operating_time_h"] == 0]
    measures = ["gross_load_mw", "heat_input_mmbtu"]
    slots = len(pd.date_range(FIRST_DAY, LAST_DAY)) * 24
    keys = hours[["date", "hour"]].drop_duplicates()
    per_day = keys.groupby("date").size()
    clock = per_day.reindex(clock_change_days(), fill_value=0)
    not_negative = (running[measures] >= 0).all(axis=1)
    possible = running.loc[running["issue"] != FAULT, "heat_rate_btu_per_kwh"]
    gap = daily_gap(hours)
    new = gap.loc[~gap["known_fault"], "gap"]

    ours = hours.groupby(hours["date"].dt.year)[
        ["operating_time_h", "gross_energy_mwh", "heat_input_mmbtu"]
    ].sum()
    theirs = annual.set_index("year")[["sumOpTime", "grossLoad", "heatInput"]]
    theirs = theirs.reindex(list(YEARS))
    ours = ours.reindex(list(YEARS))
    same = (ours / theirs.to_numpy() - 1).abs() < 0.001

    rows = [
        ("Completeness", "Every hour is there", len(keys), slots, 100),
        (
            "Completeness",
            "Load and fuel are filled in when running",
            running[measures].notna().all(axis=1).sum(),
            len(running),
            100,
        ),
        ("Uniqueness", "No hour appears twice", len(keys), len(hours), 100),
        ("Validity", "No negative load or fuel", not_negative.sum(), len(running), 100),
        (
            "Validity",
            f"Heat rate is not below {MIN_HEAT_RATE:,}, outside known faults",
            (~(possible < MIN_HEAT_RATE)).sum(),
            len(possible),
            99,
        ),
        (
            "Accuracy",
            "Fuel was measured, not filled in by EPA",
            (running["heat_input_flag"] == "Measured").sum(),
            len(running),
            95,
        ),
        (
            "Accuracy",
            "Fuel meter was not in a known fault",
            (running["issue"] != FAULT).sum(),
            len(running),
            95,
        ),
        (
            "Accuracy",
            f"No other day is over {MAX_DAILY_GAP:.0%} below its normal heat rate",
            (new >= -MAX_DAILY_GAP).sum(),
            len(new),
            100,
        ),
        (
            "Consistency",
            "No load or fuel while off",
            off[measures].isna().all(axis=1).sum(),
            len(off),
            100,
        ),
        (
            "Consistency",
            "Clock change days have 24 hours",
            (clock == 24).sum(),
            len(clock),
            100,
        ),
        (
            "Consistency",
            "Yearly totals match EPA's own",
            same.sum().sum(),
            same.size,
            100,
        ),
        (
            "Timeliness",
            f"Data reaches {LAST_DAY}",
            int(hours["date"].max() == pd.Timestamp(LAST_DAY)),
            1,
            100,
        ),
    ]
    table = pd.DataFrame(rows, columns=["dimension", "check", "good", "total", "limit"])
    score = 100 * table["good"] / table["total"]
    table["score"] = score.fillna(100)  # nothing to check, so nothing is wrong
    table["passed"] = table["score"] >= table["limit"]
    return table


def check_all(hours: pd.DataFrame, annual: pd.DataFrame) -> pd.DataFrame:
    """The checks of every unit in one table."""
    results = []
    for (plant, unit), unit_hours in hours.groupby(UNIT):
        same = (annual["facilityId"] == plant) & (annual["unitId"] == unit)
        checks = check_unit(unit_hours, annual[same])
        results.append(checks.assign(unit_key=f"{plant}-{unit}"))
    return pd.concat(results, ignore_index=True)


def usable_hours(hours: pd.DataFrame) -> pd.DataFrame:
    """What is left to model with, per unit."""
    rows = {}
    for (plant, unit), one in hours.groupby(UNIT):
        steady, fit = one[one["state"] == "steady"], one[one["fit_for_model"]]
        by_year = fit.groupby(fit["date"].dt.year).size()
        by_year = by_year.reindex(list(YEARS), fill_value=0)
        rows[f"{plant}-{unit}"] = {
            "Running hours": f"{(one['state'] != 'off').sum():,}",
            "Steady hours": f"{len(steady):,}",
            "Usable hours": f"{len(fit):,}",
            "Share of steady hours kept": f"{len(fit) / max(len(steady), 1):.1%}",
            "Usable hours a year": f"{by_year.mean():,.0f}",
            "Lowest year": f"{by_year.min():,} in {by_year.idxmin()}",
        }
    return pd.DataFrame(rows)


def percent(score: float) -> str:
    """One decimal, rounded down, so 99.98 never reads as 100."""
    return f"{math.floor(score * 10) / 10:g}%"


def markdown(table: pd.DataFrame, first: str) -> list[str]:
    """A table as Markdown lines, with the index as the first column."""
    lines = [f"| {first} | " + " | ".join(table.columns) + " |"]
    lines.append("|---" * (len(table.columns) + 1) + "|")
    for name, row in table.iterrows():
        lines.append(f"| {name} | " + " | ".join(row) + " |")
    return lines


def write_report(hours: pd.DataFrame, checks: pd.DataFrame) -> str:
    """The report as Markdown: the answer first, then the evidence."""
    order = checks["dimension"].unique()
    scores = checks.pivot_table(
        index="dimension", columns="unit_key", values="score", aggfunc="min"
    ).loc[order]
    result = checks["score"].map(percent)
    result += checks["passed"].map({True: " pass", False: " **FAIL**"})
    names = checks["check"].unique()
    detail = checks.assign(result=result).pivot(
        index="check", columns="unit_key", values="result"
    )
    detail = detail.loc[names]
    info = checks.drop_duplicates("check").set_index("check")
    detail.insert(0, "Dimension", info["dimension"])
    detail["Limit"] = info["limit"].map(lambda limit: f"{limit}%")

    per_year = hours.groupby(UNIT)["fit_for_model"].sum() / len(YEARS)
    short = per_year[per_year < MIN_STEADY_HOURS]
    failed = checks[~checks["passed"]]
    if failed.empty:
        answer = "**Fit for modeling, with the limits below.** Every check passed."
    else:
        answer = f"**Not fit for modeling yet.** {len(failed)} checks failed."
    limits = [
        "Only gross load is known, not the power sold after the plant's own use.",
        "There are no sensors from inside the turbine, only stack and load data.",
        (
            "A meter that reads too high looks the same as a worn turbine. These checks "
            "only catch readings that are too low."
        ),
        "The fault dates were set by hand. The cause is not known.",
        (
            "Unit 2 read 2 to 3% below normal from March to July 2022, around the fault. "
            "That can be weather, a real change or a smaller meter error."
        ),
        "The pass limits were chosen for this project. They are not an industry standard.",
        "Steady means at least three full hours in a row, so short runs are left out.",
        (
            f"The data ends in {YEARS[-1]}. It suits a study of the past, not live "
            "monitoring."
        ),
    ]
    if len(short):
        units = " and ".join(
            f"unit {unit} has {value:,.0f}" for (_, unit), value in short.items()
        )
        limits.insert(
            0,
            f"Usable hours are below the target of {MIN_STEADY_HOURS:,} a year: "
            f"{units}.",
        )
    return "\n".join(
        [
            "# Data readiness",
            "",
            (
                f"Hourly operation, {FIRST_DAY} to {LAST_DAY}. "
                "Written by `python -m gtperf.readiness_report`."
            ),
            "",
            "## Is the data fit for modeling?",
            "",
            answer,
            "",
            *markdown(usable_hours(hours), "Per unit"),
            "",
            "## Quality scores",
            "",
            (
                "Each score is the lowest result among the checks of that dimension, so one "
                "bad check cannot hide behind good ones."
            ),
            "",
            *markdown(scores.map(percent), "Dimension"),
            "",
            "## Checks",
            "",
            *markdown(detail, "Check"),
            "",
            "## The fuel meter fault",
            "",
            "![Heat rate against normal, spring 2022](figures/stage4_fuel_meter_fault.png)",
            "",
            "## Limits",
            "",
            *[f"- {limit}" for limit in limits],
            "",
        ]
    )


def draw_fault(gap: pd.DataFrame) -> Figure:
    """Each day's distance from the normal heat rate, around the 2022 fault."""
    days = gap[gap["date"].between("2022-03-01", "2022-05-31")]
    fig, ax = new_figure(
        "Fuel readings were up to 38% too low in spring 2022",
        "Daily heat rate against the unit's normal at the same load. EPA marked "
        "the low readings as measured.",
    )
    styles = {"1": (BLUE, "o"), "2": (ORANGE, "D")}
    for unit, one in days.groupby("epa_unit_id"):
        color, marker = styles[unit]
        ax.scatter(
            one["date"],
            100 * one["gap"],
            s=48,
            color=color,
            marker=marker,
            edgecolor="white",
            label=f"Unit {unit}",
            zorder=3,
        )
    ax.axhline(0, color=SOFT_TEXT, linewidth=1)
    ax.set(ylabel="Difference from normal (%)", xlabel="2022", ylim=(-45, 10))
    ax.xaxis.set_major_locator(mdates.DayLocator(bymonthday=[1, 15]))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    ax.legend(loc="lower left")
    return fig


def save_report(text: str) -> Path:
    """Write reports/readiness.md and return the file path."""
    path = REPORTS_DIR / "readiness.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


if __name__ == "__main__":
    hours, annual = load_report_sources()
    figure = draw_fault(daily_gap(hours))
    print(f"saved {save_figure(figure, 'stage4_fuel_meter_fault')}")
    print(f"saved {save_report(write_report(hours, check_all(hours, annual)))}")
