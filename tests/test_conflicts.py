"""Tests for gtperf.conflicts."""

import pandas as pd
import pytest

from gtperf.conflicts import (
    CASE_COLUMNS,
    compare_generators,
    epa_generators,
    find_exceptions,
    gas_turbine_year_gap,
    unmatched_generators,
    unusable_values,
)
from gtperf.master_data import CROSSWALK_COLUMNS, EIA_COLUMNS, EPA_COLUMNS


def make_generator(**changes) -> pd.DataFrame:
    """One generator whose EPA and EIA records agree, except for the given changes."""
    row = {
        "eia_plant_id": 1,
        "eia_generator_id": "004",
        "capacity_gap": 0.0,
        "start_year_gap": 0,
        "epa_mw": 100.0,
        "nameplate_mw": 100.0,
        "epa_start_year": 2001,
        "eia_operating_year": 2001,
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


@pytest.mark.parametrize("value", [None, float("nan"), float("inf"), 0.0, -5.0])
def test_a_capacity_that_cannot_be_compared_is_not_agreement(value):
    for column in ("epa_mw", "nameplate_mw"):
        generator = make_generator(**{column: value}, capacity_gap=9.0)
        assert unusable_values(generator).loc[0].to_dict() == {
            "capacity": True,
            "start_year": False,
        }
        assert find_exceptions(generator).empty  # held back, but not a conflict


@pytest.mark.parametrize("value", [None, 0, 1899, 2125])
def test_an_impossible_start_year_is_not_agreement(value):
    for column in ("epa_start_year", "eia_operating_year"):
        unusable = unusable_values(make_generator(**{column: value}))
        assert unusable.loc[0].to_dict() == {"capacity": False, "start_year": True}


def test_normal_values_can_be_compared():
    assert not unusable_values(make_generator()).any(axis=None)


def make_match_sources() -> dict[str, pd.DataFrame]:
    """Three EPA units: one matched, one not in the crosswalk, one not in EIA."""
    epa = pd.DataFrame(
        {
            "facilityId": 1,
            "unitId": ["GT1", "GT2", "GT3"],
            "facilityName": "Plant One",
            "latitude": 30.0,
            "longitude": -81.0,
            "commercialOperationDate": "2001-05-01",
            "unitType": "Combustion turbine",
            "associatedGeneratorsAndNameplateCapacity": [
                "1 (100)",
                "2 (100)",
                "3 (100)",
            ],
        }
    )
    links = [(1, "GT1", "1", 1, "1", "x"), (1, "GT3", "3", 1, "3", "x")]
    crosswalk = pd.DataFrame(links, columns=list(CROSSWALK_COLUMNS))
    eia = pd.DataFrame([dict.fromkeys(EIA_COLUMNS)]).assign(
        **{
            "Plant Code": 1,
            "Generator ID": "1",
            "Nameplate Capacity (MW)": 100.0,
            "Operating Year": 2001,
        }
    )
    return {"epa": epa, "crosswalk": crosswalk, "eia": eia}


def test_every_generator_is_compared_or_listed_as_unmatched():
    sources = make_match_sources()
    unmatched = unmatched_generators(sources)
    reasons = dict(zip(unmatched["epa_unit_id"], unmatched["reason"], strict=True))
    assert reasons == {"GT2": "not in the crosswalk", "GT3": "not in EIA-860"}
    assert len(compare_generators(sources)) + len(unmatched) == 3


def test_a_generator_listed_twice_in_eia_stops_the_comparison():
    sources = make_match_sources()
    sources["eia"] = pd.concat([sources["eia"]] * 2)
    with pytest.raises(pd.errors.MergeError):
        compare_generators(sources)
