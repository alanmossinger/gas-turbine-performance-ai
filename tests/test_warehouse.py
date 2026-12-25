"""Tests for the SQL database: every hour is kept, matched, and counted once."""

import duckdb
import pandas as pd
import pytest

from gtperf.readiness import clean_hours
from gtperf.warehouse import SQL_DIR, WAREHOUSE_PATH, build_warehouse, run_query


def make_sources() -> dict[str, pd.DataFrame]:
    """Two units at one plant for one day. Unit GT1 runs hours 5 to 6 and 10."""
    registry = pd.DataFrame(
        {
            "epa_plant_id": 1,
            "epa_unit_id": ["GT1", "GT2"],
            "eia_plant_id": 1,
            "eia_generator_id": ["1", "2"],
            "plant_name": "Plant One",
            "operator_id": "10",
            "operator": "Operator A",
            "latitude_deg": 30.0,
            "longitude_deg": -81.0,
            "link_type": "one-to-one",
            "prime_mover": "GT",
            "primary_fuel": "NG",
            "nameplate_mw": 200.0,
            "summer_capacity_mw": 180.0,
            "winter_capacity_mw": 190.0,
            "commercial_operation_date": "2011-01-14",
        }
    )
    hours = pd.DataFrame({"unitId": ["GT1", "GT2"]}).merge(
        pd.DataFrame({"hour": range(24)}), how="cross"
    )
    running = {5: 0.5, 6: 1.0, 10: 0.5}
    is_first = hours["unitId"] == "GT1"
    on = hours["hour"].map(running).where(is_first).fillna(0.0)
    hourly = hours.assign(
        facilityId=1,
        date="2023-01-07",
        opTime=on,
        grossLoad=on.where(on == 0, 100.0).where(on > 0),
        heatInput=(on * 1000).where(on > 0),
        co2Mass=0.0,
        noxMass=0.0,
        noxRate=0.0,
        heatInputMeasureFlg="Measured",
        noxRateMeasureFlg="Measured",
    )
    return {"unit_registry": registry, "unit_hours": clean_hours(hourly)}


@pytest.fixture
def database():
    """An empty database in memory."""
    with duckdb.connect() as connection:
        yield connection


def test_every_hour_is_loaded_and_matches_one_unit_and_one_plant(database):
    build_warehouse(make_sources(), database)
    joined = database.execute(
        "SELECT COUNT(*) FROM fact_unit_hour AS f "
        "JOIN dim_unit AS u ON u.unit_key = f.unit_key "
        "JOIN dim_plant AS p ON p.epa_plant_id = u.epa_plant_id "
        "JOIN dim_date AS d ON d.date = f.date"
    ).fetchall()
    assert joined == [(48,)]


def test_an_hour_of_an_unknown_unit_stops_the_build(database):
    sources = make_sources()
    sources["unit_registry"] = sources["unit_registry"].head(1)
    with pytest.raises(duckdb.ConstraintException):
        build_warehouse(sources, database)


def test_a_repeated_hour_stops_the_build(database):
    sources = make_sources()
    hourly = sources["unit_hours"]
    sources["unit_hours"] = pd.concat([hourly, hourly.head(1)])
    with pytest.raises(duckdb.ConstraintException):
        build_warehouse(sources, database)


def test_a_part_hour_counts_only_the_energy_it_produced(database):
    build_warehouse(make_sources(), database)
    result = run_query("02_aggregate_heat_rate_by_year", database).iloc[0]
    assert result["running_hours"] == 2
    assert result["energy_mwh"] == 200  # 100 MW for 2 hours, not for 3
    assert result["heat_rate_btu_per_kwh"] == 10_000


def test_a_meter_fault_changes_the_energy_but_not_the_heat_rate(database):
    sources = make_sources()
    hours = sources["unit_hours"]
    faulty = (hours["epa_unit_id"] == "GT1") & (hours["hour"] == 6)
    hours.loc[faulty, "heat_input_mmbtu"] = 600.0
    hours.loc[faulty, "issue"] = "fuel meter fault"
    build_warehouse(sources, database)
    result = run_query("02_aggregate_heat_rate_by_year", database).iloc[0]
    assert result["energy_mwh"] == 200
    assert result["heat_rate_btu_per_kwh"] == 10_000


def test_a_start_is_off_before_and_on_now(database):
    build_warehouse(make_sources(), database)
    starts = run_query("03_window_starts_by_year", database)
    assert starts.values.tolist() == [["1-GT1", 2023, 2]]


def test_the_data_check_finds_a_missing_hour(database):
    sources = make_sources()
    build_warehouse(sources, database)
    assert run_query("05_check_data", database)["found"].sum() == 0
    with duckdb.connect() as other:
        sources["unit_hours"] = sources["unit_hours"].iloc[1:]
        build_warehouse(sources, other)
        found = run_query("05_check_data", other).set_index("problem")["found"]
    assert found["days without 24 hours"] == 1


@pytest.mark.parametrize(
    "name", [file.stem for file in sorted((SQL_DIR / "queries").glob("*.sql"))]
)
def test_every_query_returns_rows(name, database):
    build_warehouse(make_sources(), database)
    assert not run_query(name, database).empty


@pytest.mark.skipif(not WAREHOUSE_PATH.exists(), reason="the database is not built")
def test_the_real_database_has_no_problems():
    with duckdb.connect(str(WAREHOUSE_PATH), read_only=True) as real:
        assert run_query("05_check_data", real)["found"].tolist() == [0] * 5
