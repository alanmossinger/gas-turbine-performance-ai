"""Report and figure: how often planned gas turbines start on the first planned date.

python -m gtperf.schedule_report writes reports/planned_projects.md and one figure.
Every number in the text is computed here from the saved tables.
"""

from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure

from gtperf.config import FIRST_MONTH, LAST_MONTH, MOVED_GENERATORS, REPORTS_DIR
from gtperf.planned import KEY, load_outcomes, load_planned
from gtperf.plots import BLUE, ORANGE, new_figure, save_figure
from gtperf.schedule import (
    HORIZON,
    TURBINES,
    date_moves,
    due_turbines,
    likely_range,
    load_turbines,
    share_started,
    to_number,
    turbine_rows,
)

BUILDING = ("(U)", "(V)", "(TS)")  # EIA stages from the start of construction on
SHOWN = [0, 3, 6, 12]


def split_by_stage(due: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """All due turbines, and the two groups by stage at the first listing."""
    building = due["first_stage"].str.startswith(BUILDING)
    return {
        "All": due,
        "Under construction when first listed": due[building],
        "Construction not started": due[~building],
    }


def never_listed(turbines: pd.DataFrame, outcomes: pd.DataFrame) -> tuple[int, int]:
    """Turbines that started after the first list, and how many were never on a list."""
    built = outcomes[outcomes["sheet"].isin(["Operating", "Retired"])]
    after = (built["start"] > to_number(pd.Series([FIRST_MONTH]))[0]).fillna(False)
    built = built[built["prime_mover"].isin(TURBINES) & after]
    listed = pd.MultiIndex.from_frame(turbines[KEY])
    moved = pd.MultiIndex.from_tuples(MOVED_GENERATORS.values())
    known = built.set_index(KEY).index.isin(listed.append(moved))
    return len(built), int((~known).sum())


def backlog(planned: pd.DataFrame) -> pd.DataFrame:
    """Planned turbines, plants and capacity in the list of each November."""
    rows = turbine_rows(planned)
    rows = rows[rows["month"].str.endswith(LAST_MONTH[-3:])]
    table = rows.groupby("month").agg(
        turbines=("listed", "size"),
        plants=("plant_id", "nunique"),
        gw=("capacity_mw", lambda mw: mw.sum() / 1000),
    )
    return table.reset_index()


def draw_curves(groups: dict[str, pd.DataFrame]) -> Figure:
    """Share running, month by month after the first planned date, by stage."""
    fig, ax = new_figure(
        "Few planned gas turbines start on the first date",
        "Share running by each month after the first planned date, U.S. turbines "
        "due by November 2025",
    )
    stages = list(groups.items())[1:]
    for (name, due), color in zip(stages, (BLUE, ORANGE), strict=True):
        share = share_started(due) * 100
        ax.plot(share.index, share, color=color, linewidth=2, marker="o", markersize=6)
        label = f"{name}\n({len(due)} turbines, {due['plant_id'].nunique()} plants)"
        ax.annotate(
            label, (7, share[7]), (0, -14), textcoords="offset points", va="top"
        )
        for month in (0, HORIZON):
            ax.annotate(
                f"{share[month]:.0f}%",
                (month, share[month]),
                (0, 9),
                textcoords="offset points",
                ha="center",
                fontweight="bold",
            )
    ax.set(
        xlabel="Months after the first planned date",
        ylabel="Turbines running (%)",
        ylim=(0, 100),
        xticks=range(0, HORIZON + 1, 3),
    )
    return fig


def share_table(groups: dict[str, pd.DataFrame]) -> list[str]:
    """Markdown rows: share running after 0, 3, 6 and 12 months."""
    lines = [
        (
            "| Turbines | Number | Plants | On the first date | 3 months later "
            "| 6 months later | 12 months later |"
        ),
        "|---|---|---|---|---|---|---|",
    ]
    for name, due in groups.items():
        share = share_started(due)
        cells = " | ".join(f"{share[k]:.0%}" for k in SHOWN)
        lines.append(f"| {name} | {len(due)} | {due['plant_id'].nunique()} | {cells} |")
    return lines


def write_report(
    turbines: pd.DataFrame, planned: pd.DataFrame, outcomes: pd.DataFrame
) -> str:
    """The whole report as Markdown."""
    end = int(turbines["last_listed"].max())
    due = due_turbines(turbines, end)
    groups = split_by_stage(due)
    share = share_started(due)
    ranges = {k: likely_range(due, k) for k in (0, HORIZON)}
    moves = date_moves(planned)
    later, earlier = (moves > 0).mean(), (moves < 0).mean()
    started, unseen = never_listed(turbines, outcomes)
    history = backlog(planned)
    now = turbines[turbines["outcome"] == "still planned"]
    biggest = now.groupby("plant_name").size().sort_values().tail(1)
    ended = due["outcome"].value_counts()
    _, building, waiting = groups.values()
    lost = (waiting["outcome"] == "canceled or postponed").mean()
    far = [
        share_started(g[g["first_plan"] - g["first_listed"] > HORIZON])[HORIZON]
        for g in (building, waiting)
    ]
    text = [
        "# Do planned gas turbines start on time?",
        "",
        (
            f"Source: EIA-860M, the monthly U.S. generator list, {FIRST_MONTH} to "
            f"{LAST_MONTH} (72 files). Evidence label: PUBLIC-OBSERVED."
        ),
        "",
        "## Answer",
        "",
        (
            f"**{share[0]:.0%} of planned gas turbines were running by the first planned "
            f"month, and {share[HORIZON]:.0%} a year after it.** With 95% confidence the "
            f"shares are between {ranges[0][0]:.0%} and {ranges[0][1]:.0%}, and between "
            f"{ranges[HORIZON][0]:.0%} and {ranges[HORIZON][1]:.0%}."
        ),
        "",
        (
            "![Share of turbines running after the first planned date]"
            "(figures/stage1_planned_start_dates.png)"
        ),
        "",
        *share_table(groups),
        "",
        (
            f"The table covers {len(due)} turbines whose first planned date was at least "
            f"{HORIZON} months before the last file. Of these, {ended.get('started', 0)} "
            f"started, {ended.get('canceled or postponed', 0)} were canceled or postponed, "
            f"{ended.get('still planned', 0)} are still planned, and "
            f"{ended.get('outcome unknown', 0)} left the list without a known outcome. "
            "Every one that did not start counts as not running."
        ),
        "",
        (
            "**What it means for planning:** look at the stage, not only the date. A "
            "turbine under construction usually comes months late. Of the turbines whose "
            f"construction had not started, {lost:.0%} were canceled or postponed."
        ),
        "",
        (
            "Part of the gap comes from time: early projects also have dates further away. "
            f"Among turbines planned more than {HORIZON} months ahead, {far[0]:.0%} of "
            f"those under construction ran a year after the date, against {far[1]:.0%} of the "
            "others. The groups are then small, so read this as a direction."
        ),
        "",
        "## How dates move",
        "",
        (
            f"From one month to the next, {later:.1%} of the dates moved later and "
            f"{earlier:.1%} moved earlier. A typical move later is "
            f"{moves[moves > 0].median():.0f} months."
        ),
        "",
        "## The list today",
        "",
        "| November | Planned turbines | Plants | Capacity (GW) |",
        "|---|---|---|---|",
        *[
            f"| {r.month[:4]} | {r.turbines} | {r.plants} | {r.gw:.1f} |"
            for r in history.itertuples()
        ],
        "",
        (
            f"One plant, {biggest.index[0]}, has {biggest.iloc[0]} of the {len(now)} "
            "turbines. So count plants or capacity, not only turbines."
        ),
        "",
        "## Limits",
        "",
        (
            "- EIA does not say why a date moved. Permits, money, parts and grid "
            "connections all look the same here. This is the owner's plan, not a "
            "manufacturer's delivery or installation schedule."
        ),
        (
            "- For turbines already on the first list, the first date is the plan in "
            f"{pd.Period(FIRST_MONTH):%B %Y}. It may have moved before."
        ),
        "- Turbines at one plant move together. The ranges above allow for that.",
        (
            f"- {unseen} of the {started} turbines that started after {FIRST_MONTH} were "
            "never on a planned list. Nothing is known about their plans."
        ),
        (
            "- Two turbines changed plant number before they started. They were linked by "
            "hand; see `MOVED_GENERATORS` in `config.py`."
        ),
        (
            "- Only generators at sites of 1 MW or more are listed. Steam turbines of "
            "combined cycle plants are left out."
        ),
        "",
        "## Reproduce",
        "",
        "```",
        "python -m gtperf.eia860m",
        "python -m gtperf.planned",
        "python -m gtperf.schedule",
        "python -m gtperf.schedule_report",
        "```",
    ]
    return "\n".join(text) + "\n"


def save_report(text: str) -> Path:
    """Write the report and return the file path."""
    path = REPORTS_DIR / "planned_projects.md"
    path.write_text(text, encoding="utf-8")
    return path


if __name__ == "__main__":
    turbines = load_turbines()
    due = due_turbines(turbines, int(turbines["last_listed"].max()))
    figure = draw_curves(split_by_stage(due))
    print(f"saved {save_figure(figure, 'stage1_planned_start_dates')}")
    report = write_report(turbines, load_planned(), load_outcomes())
    print(f"saved {save_report(report)}")
