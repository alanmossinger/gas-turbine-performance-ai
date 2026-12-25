"""Unit registry: one row per unit, built from EPA, the EPA-EIA crosswalk, and EIA-860."""

from pathlib import Path

import pandas as pd

from gtperf.config import (
    EIA860_YEAR,
    EPA_REGISTRY_YEAR,
    FACILITIES,
    INTERIM_DIR,
    RAW_DIR,
    STATE,
)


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
    "CAMD_GENERATOR_ID": "epa_generator_id",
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


# EIA-860 column -> project standard name.
EIA_COLUMNS = {
    "Plant Code": "eia_plant_id",
    "Generator ID": "eia_generator_id",
    "Utility ID": "operator_id",
    "Utility Name": "operator",
    "Prime Mover": "prime_mover",
    "Unit Code": "eia_block",  # generators in one combined cycle share this code
    "Energy Source 1": "primary_fuel",
    "Nameplate Capacity (MW)": "nameplate_mw",
    "Summer Capacity (MW)": "summer_capacity_mw",
    "Winter Capacity (MW)": "winter_capacity_mw",
    "Nameplate Power Factor": "power_factor",
    "Operating Year": "eia_operating_year",
    "Operating Month": "eia_operating_month",
}


def eia_generators(eia: pd.DataFrame) -> pd.DataFrame:
    """EIA-860 generators with standard column names and numeric values."""
    generators = eia[list(EIA_COLUMNS)].rename(columns=EIA_COLUMNS)
    capacity = ["nameplate_mw", "summer_capacity_mw", "winter_capacity_mw"]
    dates = ["eia_operating_year", "eia_operating_month"]
    numeric = [*capacity, "power_factor", *dates]
    generators[numeric] = generators[numeric].apply(pd.to_numeric, errors="coerce")
    generators["operator"] = generators["operator"].astype("str").str.strip()
    return generators.astype({"eia_plant_id": "int64", **dict.fromkeys(dates, "Int64")})


def build_registry(sources: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """One row per project unit: EPA identity, crosswalk link, and EIA attributes."""
    links = add_link_type(unit_generator_links(sources["crosswalk"]))
    generators = eia_generators(sources["eia"])
    registry = epa_units(sources["epa"]).merge(links, on=UNIT_KEY, how="left")
    registry = registry.merge(
        generators, on=GENERATOR_KEY, how="left", validate="many_to_one"
    )
    if registry.duplicated(UNIT_KEY).any():
        raise ValueError("A unit has more than one generator; see link_type.")
    return registry


def save_registry(registry: pd.DataFrame) -> Path:
    """Write the registry to the interim zone and return the file path."""
    path = INTERIM_DIR / "unit_registry.parquet"
    path.parent.mkdir(parents=True, exist_ok=True)
    registry.to_parquet(path, index=False)
    return path


if __name__ == "__main__":
    print(f"saved {save_registry(build_registry(load_registry_sources()))}")
