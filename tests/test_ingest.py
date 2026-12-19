"""Tests for gtperf.ingest."""

"""Tests for gtperf.ingest."""

import pandas as pd

from gtperf import ingest
from gtperf.ingest import HOURLY_SCHEMA, check_schema


def make_hourly_table() -> pd.DataFrame:
    """One hourly row with every column the schema expects, in the expected types."""
    return pd.DataFrame(
        {
            "facilityId": [56799],
            "unitId": ["1"],
            "date": ["2023-01-01"],
            "hour": [0],
            "opTime": [1.0],
            "grossLoad": [45.0],
            "heatInput": [500.0],
            "heatInputMeasureFlg": ["Measured"],
            "noxRate": [0.01],
            "noxRateMeasureFlg": ["Measured"],
        }
    )


def test_check_schema_passes_a_good_table():
    assert check_schema(make_hourly_table(), HOURLY_SCHEMA) == []



