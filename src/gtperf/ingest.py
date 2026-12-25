"""Pull raw data from public sources into data/raw/."""

import hashlib
import io
import json
import os
import time
import zipfile
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv

from gtperf.config import (
    EIA860_YEAR,
    EPA_REGISTRY_YEAR,
    FACILITIES,
    MANIFEST_PATH,
    PLANT_COORDS,
    RAW_DIR,
    STATE,
    YEARS,
)


def get_epa_api_key() -> str:
    """Return the EPA API key from .env; stop with a clear message if missing."""

    load_dotenv()
    key = os.getenv("EPA_API_KEY")
    if not key:
        raise RuntimeError("EPA_API_KEY is missing. Add it to the .env file.")
    return key


EPA_BASE_URL = "https://api.epa.gov/easey"
HOURLY_PATH = "emissions-mgmt/emissions/apportioned/hourly"
OPEN_METEO_URL = "https://archive-api.open-meteo.com/v1/archive"
# Ambient conditions that set air density at the compressor inlet.
WEATHER_VARS = ["temperature_2m", "relative_humidity_2m", "surface_pressure"]


# EPA-EIA crosswalk: archived by EPA in Dec 2026, so this file is a frozen snapshot.
CROSSWALK_URL = "https://raw.githubusercontent.com/USEPA/camd-eia-crosswalk/refs/heads/master/epa_eia_crosswalk.csv"
EIA860_URL = "https://www.eia.gov/electricity/data/eia860/archive/xls/eia860{year}.zip"


RAW_KINDS = ["parquet", "pdf", "xlsx"]  # raw file types listed in the manifest

# Columns every hourly EPA table must have, with the pandas type expected.
HOURLY_SCHEMA = {
    "facilityId": "int64",
    "unitId": "str",
    "date": "str",
    "hour": "int64",
    "opTime": "float64",
    "grossLoad": "float64",
    "heatInput": "float64",
    "heatInputMeasureFlg": "str",
    "noxRate": "float64",
    "noxRateMeasureFlg": "str",
}


# Columns every hourly weather table must have, with the pandas type expected.
WEATHER_SCHEMA = {
    "time": "str",
    "temperature_2m": "float64",
    "relative_humidity_2m": "float64",
    "surface_pressure": "float64",
}


# Crosswalk columns the unit-to-generator link depends on; all text as delivered.
CROSSWALK_SCHEMA = {
    "CAMD_PLANT_ID": "str",
    "CAMD_UNIT_ID": "str",
    "EIA_PLANT_ID": "str",
    "EIA_GENERATOR_ID": "str",
    "MATCH_TYPE_GEN": "str",
}


# EIA-860 generator columns the unit registry depends on; all text as delivered.
EIA860_SCHEMA = {
    "Plant Code": "str",
    "Generator ID": "str",
    "Prime Mover": "str",
    "Nameplate Capacity (MW)": "str",
    "Summer Capacity (MW)": "str",
    "Winter Capacity (MW)": "str",
    "Operating Year": "str",
}


def save_raw(df: pd.DataFrame, relative_path: str) -> Path:
    """Write a table to data/raw/ as Parquet and return the file path."""
    path = RAW_DIR / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def check_schema(df: pd.DataFrame, schema: dict[str, str]) -> list[str]:
    """Return a list of problems: missing columns or unexpected types."""
    problems = []
    for column, expected in schema.items():
        if column not in df.columns:
            problems.append(f"missing column {column}")
        elif str(df[column].dtype) != expected:
            problems.append(f"{column} is {df[column].dtype}, expected {expected}")
    return problems


def file_checksum(path: Path) -> str:
    """Return the SHA-256 fingerprint of a file; any change to the file changes it."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


def manifest_entry(path: Path) -> dict:
    """Describe one raw file: dataset, pull time (UTC), row count, checksum."""
    relative = path.relative_to(RAW_DIR)
    pulled = datetime.fromtimestamp(path.stat().st_mtime, tz=UTC)
    return {
        "file": relative.as_posix(),
        "dataset": relative.parent.as_posix(),
        "pulled_at_utc": pulled.isoformat(timespec="seconds"),
        "rows": len(pd.read_parquet(path)) if path.suffix == ".parquet" else None,
        "bytes": path.stat().st_size,
        "sha256": file_checksum(path),
    }


def save_manifest() -> Path:
    """Add new raw files to MANIFEST.json; stop if a listed file has changed.

    A listed file keeps its first entry, also when the file is gone.
    """
    listed = {}
    if MANIFEST_PATH.exists():
        old = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
        listed = {entry["file"]: entry for entry in old}
    files = [p for kind in RAW_KINDS for p in RAW_DIR.rglob(f"*.{kind}")]
    found = {path.relative_to(RAW_DIR).as_posix(): path for path in files}
    changed = [
        name
        for name, path in found.items()
        if name in listed and file_checksum(path) != listed[name]["sha256"]
    ]
    if changed:
        raise ValueError(
            f"Raw files changed since download: {', '.join(changed)}. Restore them, or "
            "remove their entries from MANIFEST.json to accept the new content."
        )
    new = {name: manifest_entry(p) for name, p in found.items() if name not in listed}
    entries = [entry for _, entry in sorted((listed | new).items())]
    MANIFEST_PATH.write_text(json.dumps(entries, indent=2), encoding="utf-8")
    return MANIFEST_PATH


def get_unit_attributes(state: str, year: int) -> pd.DataFrame:
    """Return one row per EPA-reported unit in a state for one year."""
    return epa_get_all(
        "facilities-mgmt/facilities/attributes", {"stateCode": state, "year": year}
    )


def get_annual_emissions(state: str, year: int) -> pd.DataFrame:
    """Return one row per unit with yearly operating hours, load, and heat input."""
    return epa_get_all(
        "emissions-mgmt/emissions/apportioned/annual",
        {"stateCode": state, "year": year},
    )


def pull_annual_emissions(state: str, years: range) -> list[Path]:
    """Save yearly unit totals to data/raw/; skip years already on disk."""
    paths = []
    for year in years:
        relative_path = f"epa/annual/{state}_{year}.parquet"
        if (RAW_DIR / relative_path).exists():
            print(f"skip {relative_path}: already on disk")
        else:
            save_raw(get_annual_emissions(state, year), relative_path)
            print(f"saved {relative_path}")
        paths.append(RAW_DIR / relative_path)
    return paths


def get_with_retry(url: str, params: dict, headers: dict, attempts: int = 4):
    """GET a URL; on network errors or 429/5xx replies, wait and try again."""
    for attempt in range(attempts):
        if attempt:
            time.sleep(2**attempt)
        try:
            response = requests.get(url, params=params, headers=headers, timeout=120)
            if response.status_code not in (429, 500, 502, 503, 504):
                response.raise_for_status()
                return response
        except (requests.ConnectionError, requests.Timeout):
            pass
    raise RuntimeError(f"Request failed after {attempts} attempts: {url}")


def epa_get_all(path: str, params: dict, per_page: int = 500) -> pd.DataFrame:
    """Call an EPA endpoint page by page and return all rows as one table."""
    headers = {"x-api-key": get_epa_api_key()}
    rows, page = [], 1
    while True:
        query = {**params, "page": page, "perPage": per_page}
        response = get_with_retry(f"{EPA_BASE_URL}/{path}", query, headers)
        items = response.json()["items"]
        rows.extend(items)
        if len(items) < per_page:
            return pd.DataFrame(rows)
        page += 1


def get_hourly_weather(lat: float, lon: float, year: int) -> pd.DataFrame:
    """Hourly weather for one point and one calendar year, in UTC, from Open-Meteo."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "start_date": f"{year}-01-01",
        "end_date": f"{year}-12-31",
        "hourly": ",".join(WEATHER_VARS),
        "timezone": "GMT",
    }
    response = get_with_retry(OPEN_METEO_URL, params, headers={})
    hourly = pd.DataFrame(response.json()["hourly"])
    return hourly.astype({"relative_humidity_2m": "float64"})


def get_crosswalk() -> pd.DataFrame:
    """The EPA-EIA crosswalk as delivered, every column read as text."""
    response = get_with_retry(CROSSWALK_URL, params={}, headers={})
    return pd.read_csv(io.BytesIO(response.content), dtype=str)


def get_eia860_generators(year: int) -> pd.DataFrame:
    """EIA-860 operable generators for one year, as delivered, every column as text."""
    response = get_with_retry(EIA860_URL.format(year=year), params={}, headers={})
    with zipfile.ZipFile(io.BytesIO(response.content)) as archive:
        workbook = archive.read(f"3_1_Generator_Y{year}.xlsx")
    generators = pd.read_excel(
        io.BytesIO(workbook), sheet_name="Operable", header=1, dtype=str
    )
    return generators[generators["Plant Code"].notna()]


def pull_if_missing(
    relative_path: str,
    fetch: Callable[[], pd.DataFrame],
    schema: dict[str, str] | None = None,
) -> Path | None:
    """Fetch and save to data/raw/ unless the file exists; refuse bad tables."""
    if (RAW_DIR / relative_path).exists():
        print(f"skip {relative_path}: already on disk")
        return RAW_DIR / relative_path
    df = fetch()
    problems = check_schema(df, schema) if schema else []
    if problems:
        print(f"REJECTED {relative_path}: {problems}")
        return None
    save_raw(df, relative_path)
    print(f"saved {relative_path}")
    return RAW_DIR / relative_path


def pull_hourly_emissions(facility_id: int, years: range) -> list[Path]:
    """Save hourly data for every unit at one plant, one file per year."""
    paths = []
    for year in years:
        params = {
            "facilityId": facility_id,
            "beginDate": f"{year}-01-01",
            "endDate": f"{year}-12-31",
        }
        path = pull_if_missing(
            f"epa/hourly/{facility_id}_{year}.parquet",
            lambda params=params: epa_get_all(HOURLY_PATH, params),
            HOURLY_SCHEMA,
        )
        if path:
            paths.append(path)
    return paths


def pull_weather(facility_id: int, years: range) -> list[Path]:
    """Save hourly weather at one plant's location, one file per year, in UTC."""
    lat, lon = PLANT_COORDS[facility_id]
    paths = []
    for year in years:
        path = pull_if_missing(
            f"open_meteo/hourly/{facility_id}_{year}.parquet",
            lambda year=year: get_hourly_weather(lat, lon, year),
            WEATHER_SCHEMA,
        )
        if path:
            paths.append(path)
    return paths


def pull_crosswalk() -> Path | None:
    """Save the EPA-EIA crosswalk once; it is frozen, so a re-run never downloads."""
    return pull_if_missing(
        "epa_eia_crosswalk/crosswalk.parquet", get_crosswalk, CROSSWALK_SCHEMA
    )


def pull_eia860(year: int) -> Path | None:
    """Save one year's EIA-860 operable generators, unless already on disk."""
    return pull_if_missing(
        f"eia860/generators/{year}.parquet",
        lambda: get_eia860_generators(year),
        EIA860_SCHEMA,
    )


def main() -> None:
    """Recreate all raw data from public sources; a second run downloads nothing."""
    pull_if_missing(
        f"epa/unit_attributes/{STATE}_{EPA_REGISTRY_YEAR}.parquet",
        lambda: get_unit_attributes(STATE, EPA_REGISTRY_YEAR),
    )
    pull_annual_emissions(STATE, YEARS)
    for facility_id in FACILITIES:
        pull_hourly_emissions(facility_id, YEARS)
        pull_weather(facility_id, YEARS)
    pull_crosswalk()
    pull_eia860(EIA860_YEAR)
    print(f"manifest written: {save_manifest()}")


if __name__ == "__main__":
    main()
