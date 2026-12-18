"""Pull raw data from public sources into data/raw/."""

import os
import time
from collections.abc import Callable
from pathlib import Path

import pandas as pd
import requests
from dotenv import load_dotenv


def get_epa_api_key() -> str:
    """Return the EPA API key from .env; stop with a clear message if missing."""

    load_dotenv()
    key = os.getenv("EPA_API_KEY")
    if not key:
        raise RuntimeError("EPA_API_KEY is missing. Add it to the .env file.")
    return key


EPA_BASE_URL = "https://api.epa.gov/easey"

PROJECT_ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = PROJECT_ROOT / "data" / "raw"


def save_raw(df: pd.DataFrame, relative_path: str) -> Path:
    """Write a table to data/raw/ as Parquet and return the file path."""
    path = RAW_DIR / relative_path
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path




def get_unit_attributes(state: str, year: int) -> pd.DataFrame:
    """Return one row per EPA-reported unit in a state for one year."""
    return epa_get_all("facilities-mgmt/facilities/attributes",
                       {"stateCode": state, "year": year})


def get_annual_emissions(state: str, year: int) -> pd.DataFrame:
    """Return one row per unit with yearly operating hours, load, and heat input."""
    return epa_get_all("emissions-mgmt/emissions/apportioned/annual",
                       {"stateCode": state, "year": year})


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


def pull_if_missing(relative_path: str, fetch: Callable[[], pd.DataFrame]) -> Path:
    """Run fetch() and save the result to data/raw/, unless the file exists."""
    if (RAW_DIR / relative_path).exists():
        print(f"skip {relative_path}: already on disk")
    else:
        save_raw(fetch(), relative_path)
        print(f"saved {relative_path}")
    return RAW_DIR / relative_path


def pull_hourly_emissions(facility_id: int, years: range) -> list[Path]:
    """Save hourly data for every unit at one plant, one file per year."""
    paths = []
    for year in years:
        params = {"facilityId": facility_id,
                  "beginDate": f"{year}-01-01", "endDate": f"{year}-12-31"}
        paths.append(pull_if_missing(
            f"epa/hourly/{facility_id}_{year}.parquet",
            lambda: epa_get_all("emissions-mgmt/emissions/apportioned/hourly", params)))
    return paths