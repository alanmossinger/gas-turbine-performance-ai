"""Unit registry: one row per unit, built from EPA, the EPA-EIA crosswalk, and EIA-860."""

import pandas as pd

from gtperf.config import EIA860_YEAR, EPA_REGISTRY_YEAR, FACILITIES, RAW_DIR, STATE


def load_registry_sources() -> dict[str, pd.DataFrame]:
    """Read the three raw tables the registry is built from."""
    return {
        "epa": pd.read_parquet(
            RAW_DIR / f"epa/unit_attributes/{STATE}_{EPA_REGISTRY_YEAR}.parquet"
        ),
        "crosswalk": pd.read_parquet(RAW_DIR / "epa_eia_crosswalk/crosswalk.parquet"),
        "eia": pd.read_parquet(RAW_DIR / f"eia860/generators/{EIA860_YEAR}.parquet"),
    }


# EPA column -> project standard name (see the data dictionary).
EPA_COLUMNS = {
    "facilityId": "epa_plant_id",
    "unitId": "epa_unit_id",
    "facilityName": "plant_name",
    "latitude": "latitude_deg",
    "longitude": "longitude_deg",
    "commercialOperationDate": "commercial_operation_date",
}


def epa_units(epa: pd.DataFrame) -> pd.DataFrame:
    """Project units from the EPA unit attributes, with standard column names."""
    ours = epa[epa["facilityId"].isin(list(FACILITIES))]
    return ours[list(EPA_COLUMNS)].rename(columns=EPA_COLUMNS).reset_index(drop=True)


# Crosswalk column -> project standard name.
CROSSWALK_COLUMNS = {
    "CAMD_PLANT_ID": "epa_plant_id",
    "CAMD_UNIT_ID": "epa_unit_id",
    "EIA_PLANT_ID": "eia_plant_id",
    "EIA_GENERATOR_ID": "eia_generator_id",
    "MATCH_TYPE_GEN": "match_type",
}


def unit_generator_links(crosswalk: pd.DataFrame) -> pd.DataFrame:
    """Every matched EPA unit to EIA generator pair in the crosswalk, once each."""
    links = crosswalk[list(CROSSWALK_COLUMNS)].rename(columns=CROSSWALK_COLUMNS)
    links = links.dropna(subset=["eia_generator_id"])
    links = links.drop_duplicates(
        subset=["epa_plant_id", "epa_unit_id", "eia_plant_id", "eia_generator_id"]
    )
    return links.astype({"epa_plant_id": "int64", "eia_plant_id": "int64"}).reset_index(
        drop=True
    )


UNIT_KEY = ["epa_plant_id", "epa_unit_id"]
GENERATOR_KEY = ["eia_plant_id", "eia_generator_id"]


def add_link_type(links: pd.DataFrame) -> pd.DataFrame:
    """Label each unit's link to its generators, for example one-to-one."""
    generators = links.groupby(UNIT_KEY)["eia_generator_id"].transform("size")
    sharing = links.groupby(GENERATOR_KEY)["epa_unit_id"].transform("size")
    units = links.assign(sharing=sharing).groupby(UNIT_KEY)["sharing"].transform("max")
    word = {True: "many", False: "one"}
    return links.assign(
        link_type=(units > 1).map(word) + "-to-" + (generators > 1).map(word)
    )
