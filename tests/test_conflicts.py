"""Tests for gtperf.conflicts."""

import pandas as pd

from gtperf.conflicts import (
    CASE_COLUMNS,
    epa_generators,
    find_exceptions,
    gas_turbine_year_gap,
)
from gtperf.master_data import EPA_COLUMNS


def make_generator(**changes) -> pd.DataFrame:
    """One generator whose EPA and EIA records agree, except for the given changes."""
    row = {
        "eia_plant_id": 1,
        "eia_generator_id": "004",
        "capacity_gap": 0.0,
        "start_year_gap": 0,
    }
    others = [name for name in CASE_COLUMNS if name not in ("case_id", "issue", *row)]
    return pd.DataFrame([row | changes]).reindex(columns=[*row, *others])


def test_generator_text_becomes_one_row_per_generator():
    unit = dict.fromkeys(EPA_COLUMNS) | {
        "unitId": "2",
        "unitType": "Combined cycle",
        "commercialOperationDate": "1995-07-01",
        "associatedGeneratorsAndNameplateCapacity": "2A (40), CT 2 (80.5)",
    }
    rows = epa_generators(pd.DataFrame([unit, unit | {"unitType": "Boiler"}]))
    assert list(rows["epa_generator_id"]) == ["2A", "CT 2"]
    assert list(rows["epa_mw"]) == [40.0, 80.5]
    assert list(rows["epa_start_year"]) == [1995, 1995]


def test_records_that_agree_are_not_cases():
    assert find_exceptions(make_generator()).empty
    assert find_exceptions(make_generator(capacity_gap=0.05, start_year_gap=1)).empty


def test_each_case_says_what_is_wrong():
    def issue(**changes) -> str:
        return find_exceptions(make_generator(**changes)).loc[0, "issue"]

    assert issue(capacity_gap=0.06) == "capacity"
    assert issue(start_year_gap=2) == "start_year"
    assert issue(capacity_gap=0.06, start_year_gap=2) == "capacity + start_year"


def test_case_id_keeps_the_leading_zeros():
    assert find_exceptions(make_generator(capacity_gap=1)).loc[0, "case_id"] == "1-004"


def test_gas_turbine_gap_only_looks_inside_the_same_block():
    eia = pd.DataFrame(
        [
            (1, "GT1", "CC1", "CT", 2003),
            (1, "GT2", "CC2", "CT", 2010),
            (1, "GT3", None, "CT", 2012),
        ],
        columns=[
            "eia_plant_id",
            "eia_generator_id",
            "eia_block",
            "prime_mover",
            "eia_operating_year",
        ],
    )
    steam = pd.DataFrame(
        {
            "eia_plant_id": [1, 1],
            "eia_generator_id": ["ST1", "ST9"],
            "eia_block": ["CC1", None],
            "epa_start_year": [2002, 2012],
        }
    )
    gap = gas_turbine_year_gap(steam, eia)
    assert gap.to_dict() == {(1, "ST1"): 1}  # ST9 has no block, so no evidence
