"""A small SQL database: units, plants, dates, and one row per unit and hour.

python -m gtperf.warehouse builds it and runs every query in sql/queries.
"""

from pathlib import Path

import duckdb
import pandas as pd

from gtperf.config import (
    FACILITIES,
    INTERIM_DIR,
    PROCESSED_DIR,
    PROJECT_ROOT,
    RAW_DIR,
    YEARS,
)

SQL_DIR = PROJECT_ROOT / "sql"
WAREHOUSE_PATH = PROCESSED_DIR / "warehouse.duckdb"


def load_warehouse_sources() -> dict[str, pd.DataFrame]:
    """Read the unit registry and the hourly data of every project plant."""
    hourly = [
        pd.read_parquet(RAW_DIR / f"epa/hourly/{facility_id}_{year}.parquet")
        for facility_id in FACILITIES
        for year in YEARS
    ]
    return {
        "unit_registry": pd.read_parquet(INTERIM_DIR / "unit_registry.parquet"),
        "epa_hourly": pd.concat(hourly, ignore_index=True),
    }


def build_warehouse(
    sources: dict[str, pd.DataFrame], database: duckdb.DuckDBPyConnection
) -> None:
    """Run the files in sql/tables in order; stop if any hourly row was lost."""
    for name, table in sources.items():
        database.register(name, table)
    for file in sorted((SQL_DIR / "tables").glob("*.sql")):
        database.execute(file.read_text(encoding="utf-8"))
    count = "SELECT COUNT(*) FROM fact_unit_hour"
    loaded = database.execute(count).fetchall()[0][0]
    if loaded != len(sources["epa_hourly"]):
        raise ValueError(f"{loaded} of {len(sources['epa_hourly'])} hours were loaded.")


def save_warehouse(sources: dict[str, pd.DataFrame]) -> Path:
    """Build the database in a new file, then replace the old one."""
    WAREHOUSE_PATH.parent.mkdir(parents=True, exist_ok=True)
    new = WAREHOUSE_PATH.with_suffix(".new")
    new.unlink(missing_ok=True)
    with duckdb.connect(str(new)) as database:
        build_warehouse(sources, database)
    return new.replace(WAREHOUSE_PATH)


def run_query(name: str, database: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """The result of one file in sql/queries, given its name without .sql."""
    path = SQL_DIR / "queries" / f"{name}.sql"
    return database.execute(path.read_text(encoding="utf-8")).df()


if __name__ == "__main__":
    print(f"saved {save_warehouse(load_warehouse_sources())}")
    with duckdb.connect(str(WAREHOUSE_PATH), read_only=True) as database:
        for file in sorted((SQL_DIR / "queries").glob("*.sql")):
            result = run_query(file.stem, database)
            print(f"\n{file.stem}\n{result.to_string(index=False)}")
