"""Tests for gtperf.master_data."""

import pandas as pd
import pytest

from gtperf import master_data as md
from gtperf.config import FACILITIES
from gtperf.master_data import GENERATOR_KEY, UNIT_KEY, add_link_type


def test_link_type_looks_at_all_generators_of_a_unit():
    links = pd.DataFrame(
        [
            (1, "A", 1, "GT1"),  # own generator
            (1, "B", 1, "GT2"),  # own generator, and shares ST with C
            (1, "B", 1, "ST"),
            (1, "C", 1, "ST"),  # only the shared one
            (1, "D", 1, "GT3"),  # two generators of its own
            (1, "D", 1, "GT4"),
        ],
        columns=UNIT_KEY + GENERATOR_KEY,
    )
    units = add_link_type(links).drop_duplicates(UNIT_KEY)
    assert list(units["link_type"]) == [
        "one-to-one",
        "many-to-many",
        "many-to-one",
        "one-to-many",
    ]


def make_sources(generators: list[str]) -> dict[str, pd.DataFrame]:
    """The three raw tables for one made-up unit linked to these generators."""
    plant = next(iter(FACILITIES))
    epa = [{"facilityId": plant, "unitId": "1"}]
    link = {"CAMD_PLANT_ID": plant, "CAMD_UNIT_ID": "1", "EIA_PLANT_ID": plant}
    crosswalk = [{**link, "EIA_GENERATOR_ID": g} for g in generators]
    eia = [{"Plant Code": plant, "Generator ID": g} for g in generators]
    return {
        "epa": pd.DataFrame(epa, columns=list(md.EPA_COLUMNS)),
        "crosswalk": pd.DataFrame(crosswalk, columns=list(md.CROSSWALK_COLUMNS)),
        "eia": pd.DataFrame(eia, columns=list(md.EIA_COLUMNS)),
    }


def test_registry_has_one_row_per_unit():
    registry = md.build_registry(make_sources(["GT1"]))
    assert len(registry) == 1
    assert registry.loc[0, "eia_generator_id"] == "GT1"


def test_registry_stops_when_a_unit_has_two_generators():
    with pytest.raises(ValueError, match="more than one generator"):
        md.build_registry(make_sources(["GT1", "ST"]))


def test_generator_ids_keep_their_leading_zeros():
    sources = make_sources(["004"])
    sources["eia"]["Utility Name"] = "Test Utility"
    registry = md.build_registry(sources)
    assert registry.loc[0, "eia_generator_id"] == "004"
    assert registry.loc[0, "operator"] == "Test Utility"


def test_spaces_around_operator_names_are_removed():
    sources = make_sources(["GT1"])
    sources["eia"]["Utility Name"] = "Test Utility "
    assert md.build_registry(sources).loc[0, "operator"] == "Test Utility"
