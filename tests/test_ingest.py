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


def test_rejected_table_is_not_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "RAW_DIR", tmp_path)
    bad = make_hourly_table().drop(columns="grossLoad")
    result = ingest.pull_if_missing("epa/hourly/bad.parquet", lambda: bad, HOURLY_SCHEMA)
    assert result is None
    assert not (tmp_path / "epa/hourly/bad.parquet").exists()


def test_good_table_is_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "RAW_DIR", tmp_path)
    result = ingest.pull_if_missing("epa/hourly/good.parquet", make_hourly_table, HOURLY_SCHEMA)
    assert result == tmp_path / "epa/hourly/good.parquet"
    assert result.exists()
