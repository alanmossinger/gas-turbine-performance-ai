"""Pull raw data from public sources into data/raw/."""

import os

from dotenv import load_dotenv

import pandas as pd
import requests



def get_epa_api_key() -> str:
    """Return the EPA API key from .env; stop with a clear message if missing."""

    load_dotenv()
    key = os.getenv("EPA_API_KEY")
    if not key:
        raise RuntimeError("EPA_API_KEY is missing. Add it to the .env file.")
    return key


EPA_BASE_URL = "https://api.epa.gov/easey"


def get_unit_attributes(state: str, year: int) -> pd.DataFrame:
    """Return one row per EPA-reported unit in a state for one year."""
    url = f"{EPA_BASE_URL}/facilities-mgmt/facilities/attributes"
    params = {"stateCode": state, "year": year, "page": 1, "perPage": 500}
    headers = {"x-api-key": get_epa_api_key()}
    response = requests.get(url, params=params, headers=headers, timeout=60)
    response.raise_for_status()
    return pd.DataFrame(response.json()["items"])


def get_annual_emissions(state: str, year: int) -> pd.DataFrame:
    """Return one row per unit with yearly operating hours, load, and heat input."""
    url = f"{EPA_BASE_URL}/emissions-mgmt/emissions/apportioned/annual"
    params = {"stateCode": state, "year": year, "page": 1, "perPage": 500}
    headers = {"x-api-key": get_epa_api_key()}
    response = requests.get(url, params=params, headers=headers, timeout=60)
    response.raise_for_status()
    return pd.DataFrame(response.json()["items"])