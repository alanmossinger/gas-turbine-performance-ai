"""How often do planned U.S. gas turbines start on the date first planned?

python -m gtperf.schedule reads the planned generator history, follows every gas turbine
from its first listing, and writes data/processed/planned_turbines.parquet.
A "turbine" is one generator with prime mover GT, CT or CS. Steam turbines are left out.
"""

from pathlib import Path

import numpy as np
import pandas as pd

from gtperf.config import MOVED_GENERATORS, PROCESSED_DIR
from gtperf.planned import KEY, load_outcomes, load_planned

TURBINES = ["GT", "CT", "CS"]  # simple cycle, combined cycle, single shaft
HORIZON = 12  # months after the first planned date
FIRST_LIST, ADDED = "On the first list", "Added later"


def to_number(month: pd.Series) -> pd.Series:
    """2024-03 -> months since year 0, the same scale as the planned dates."""
    date = pd.to_datetime(month, format="%Y-%m")
    return (date.dt.year * 12 + date.dt.month - 1).astype("Int64")


def to_text(number: int) -> str:
    """Months since year 0 -> 2024-03."""
    return f"{number // 12}-{number % 12 + 1:02d}"


def turbine_rows(planned: pd.DataFrame) -> pd.DataFrame:
    """Every monthly listing of a gas turbine, oldest first."""
    rows = planned[planned["prime_mover"].isin(TURBINES)]
    rows = rows.assign(listed=to_number(rows["month"]))
    return rows.sort_values([*KEY, "listed"]).reset_index(drop=True)


def follow_turbines(planned: pd.DataFrame, outcomes: pd.DataFrame) -> pd.DataFrame:
    """One row per turbine: first and last plan, and what happened to it."""
    rows = turbine_rows(planned)
    end = rows["listed"].max()
    turbines = rows.groupby(KEY, as_index=False).agg(
        plant_name=("plant_name", "last"),
        state=("state", "last"),
        capacity_mw=("capacity_mw", "last"),
        first_stage=("stage", "first"),
        first_listed=("listed", "min"),
        last_listed=("listed", "max"),
        first_plan=("start", "first"),
        last_plan=("start", "last"),
    )
    pairs = zip(turbines["plant_id"], turbines["generator_id"], strict=True)
    built_as = [MOVED_GENERATORS.get(pair, pair) for pair in pairs]
    keys = pd.MultiIndex.from_tuples(built_as)
    built = outcomes[outcomes["sheet"].isin(["Operating", "Retired"])]
    turbines["started"] = built.set_index(KEY)["start"].reindex(keys).to_numpy()
    turbines["started"] = turbines["started"].astype("Int64")
    canceled = outcomes[outcomes["sheet"] == "Canceled or Postponed"]
    latest = canceled[canceled["month"] == canceled["month"].max()].set_index(KEY).index
    turbines["outcome"] = np.select(
        [
            turbines["started"].notna(),
            turbines["last_listed"] == end,
            keys.isin(latest),
        ],
        ["started", "still planned", "canceled or postponed"],
        "outcome unknown",
    )
    on_first = turbines["first_listed"] == rows["listed"].min()
    turbines["group"] = np.where(on_first, FIRST_LIST, ADDED)
    return turbines


def due_turbines(turbines: pd.DataFrame, end: int) -> pd.DataFrame:
    """Turbines whose first planned date is at least HORIZON months before the end."""
    return turbines[turbines["first_plan"] + HORIZON <= end]


def share_started(due: pd.DataFrame) -> pd.Series:
    """Share of the due turbines running 0, 1, 2 ... months after the first plan."""
    late = (due["started"] - due["first_plan"]).astype("Float64")
    return pd.Series(
        {k: float((late <= k).fillna(False).mean()) for k in range(HORIZON + 1)}
    )


def likely_range(due: pd.DataFrame, months: int, draws: int = 2000) -> tuple:
    """95% range of that share. Whole plants are redrawn: their units move together."""
    late = (due["started"] - due["first_plan"]).astype("Float64")
    ok = (late <= months).fillna(False).astype(int)
    plants = ok.groupby(due["plant_id"]).agg(["sum", "size"]).to_numpy()
    picks = np.random.default_rng(42).integers(len(plants), size=(draws, len(plants)))
    totals = plants[picks].sum(axis=1)
    return tuple(np.quantile(totals[:, 0] / totals[:, 1], [0.025, 0.975]))


def date_moves(planned: pd.DataFrame) -> pd.Series:
    """Months each planned date moved since the turbine's previous listing."""
    rows = turbine_rows(planned)
    return rows.groupby(KEY)["start"].diff().dropna().astype(int)


def save_turbines(turbines: pd.DataFrame) -> Path:
    """Write one row per turbine and return the file path."""
    path = PROCESSED_DIR / "planned_turbines.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    turbines.to_parquet(path, index=False)
    return path


def load_turbines() -> pd.DataFrame:
    """Read the saved table, one row per turbine."""
    return pd.read_parquet(PROCESSED_DIR / "planned_turbines.parquet")


if __name__ == "__main__":
    turbines = follow_turbines(load_planned(), load_outcomes())
    print(pd.crosstab(turbines["group"], turbines["outcome"]).to_string())
    print(f"saved {save_turbines(turbines)}")
