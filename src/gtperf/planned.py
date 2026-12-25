"""One table of every planned U.S. generator in every monthly EIA-860M workbook.

python -m gtperf.planned reads the workbooks and writes two tables to data/interim/:
planned_generators (one row per generator and month) and generator_outcomes (what the
sheets say happened: operating, retired, or canceled or postponed).
"""

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import pandas as pd

from gtperf.config import INTERIM_DIR, LAST_MONTH
from gtperf.eia860m import FOLDER, wanted_months

KEY = ["plant_id", "generator_id"]
# Workbook column -> project name. A sheet that lacks one of its columns stops the run.
IDENTITY = {
    "Entity Name": "owner",
    "Plant ID": "plant_id",
    "Plant Name": "plant_name",
    "Plant State": "state",
    "Generator ID": "generator_id",
    "Nameplate Capacity (MW)": "capacity_mw",
    "Technology": "technology",
    "Energy Source Code": "fuel",
    "Prime Mover Code": "prime_mover",
}
DATES = {
    "Planned": ("Planned Operation Year", "Planned Operation Month"),
    "Operating": ("Operating Year", "Operating Month"),
    "Retired": ("Operating Year", "Operating Month"),
}


def month_number(year: pd.Series, month: pd.Series) -> pd.Series:
    """Months since year 0, so that two dates can be subtracted; empty if unknown."""
    year = pd.to_numeric(year, errors="coerce")
    month = pd.to_numeric(month, errors="coerce").where(lambda m: m.between(1, 12))
    return (year * 12 + month - 1).astype("Int64")


def tidy_sheet(raw: pd.DataFrame, sheet: str, month: str) -> pd.DataFrame:
    """Turn one sheet, read without a header, into a table with project names."""
    is_header = raw.apply(lambda column: column.str.strip() == "Plant ID").any(axis=1)
    if not is_header.any():
        raise ValueError(f"{month} {sheet}: no header row found")
    top = is_header.idxmax()
    table = raw.loc[top + 1 :].set_axis(raw.loc[top].str.strip(), axis=1)
    status = {"Status": "stage"} if sheet == "Planned" else {}
    wanted = IDENTITY | status
    missing = [c for c in [*wanted, *DATES.get(sheet, ())] if c not in table.columns]
    if missing:
        raise ValueError(f"{month} {sheet}: missing {', '.join(missing)}")
    tidy = table[list(wanted)].rename(columns=wanted)
    tidy = tidy.apply(lambda column: column.str.strip())
    if sheet in DATES:
        year, start = DATES[sheet]
        tidy["start"] = month_number(table[year], table[start])
    tidy = tidy[pd.to_numeric(tidy["plant_id"], errors="coerce").notna()]  # drop notes
    tidy["plant_id"] = tidy["plant_id"].astype("int64")
    tidy["capacity_mw"] = pd.to_numeric(tidy["capacity_mw"], errors="coerce")
    if tidy.duplicated(KEY).any():
        raise ValueError(f"{month} {sheet}: a generator is listed twice")
    return tidy.assign(sheet=sheet, month=month).reset_index(drop=True)


def read_month(month: str) -> pd.DataFrame:
    """The sheets needed from one workbook. Only the last month needs what operates."""
    sheets = ["Planned", "Canceled or Postponed"]
    if month == LAST_MONTH:
        sheets += ["Operating", "Retired"]
    raw = pd.read_excel(
        FOLDER / f"{month}.xlsx",
        sheet_name=sheets,
        header=None,
        dtype=str,
        keep_default_na=False,
    )
    tables = [tidy_sheet(table, sheet, month) for sheet, table in raw.items()]
    return pd.concat(tables, ignore_index=True)


def load_planned() -> pd.DataFrame:
    """Read the saved history of planned generators."""
    return pd.read_parquet(INTERIM_DIR / "planned_generators.parquet")


def load_outcomes() -> pd.DataFrame:
    """Read what happened to each generator."""
    return pd.read_parquet(INTERIM_DIR / "generator_outcomes.parquet")


def save_tables(rows: pd.DataFrame) -> tuple[Path, Path]:
    """Write the planned rows and the outcome rows, and return the two paths."""
    planned = INTERIM_DIR / "planned_generators.parquet"
    outcomes = INTERIM_DIR / "generator_outcomes.parquet"
    is_planned = rows["sheet"] == "Planned"
    rows[is_planned].drop(columns="sheet").to_parquet(planned, index=False)
    rows[~is_planned].drop(columns="stage").to_parquet(outcomes, index=False)
    return planned, outcomes


if __name__ == "__main__":
    with ProcessPoolExecutor(6) as pool:
        rows = pd.concat(pool.map(read_month, wanted_months()), ignore_index=True)
    print(rows["sheet"].value_counts().to_string())
    for path in save_tables(rows):
        print(f"saved {path}")
