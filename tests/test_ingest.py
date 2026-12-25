"""Tests for gtperf.ingest."""

import json

import pandas as pd
import pytest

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
    result = ingest.pull_if_missing(
        "epa/hourly/bad.parquet", lambda: bad, HOURLY_SCHEMA
    )
    assert result is None
    assert not (tmp_path / "epa/hourly/bad.parquet").exists()


def test_good_table_is_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "RAW_DIR", tmp_path)
    result = ingest.pull_if_missing(
        "epa/hourly/good.parquet", make_hourly_table, HOURLY_SCHEMA
    )
    assert result == tmp_path / "epa/hourly/good.parquet"
    assert result.exists()


def test_the_manifest_adds_new_files_and_notices_a_changed_one(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "RAW_DIR", tmp_path)
    monkeypatch.setattr(ingest, "MANIFEST_PATH", tmp_path / "MANIFEST.json")
    ingest.save_raw(make_hourly_table(), "a.parquet")
    first = json.loads(ingest.save_manifest().read_text(encoding="utf-8"))
    ingest.save_raw(make_hourly_table(), "b.parquet")
    second = json.loads(ingest.save_manifest().read_text(encoding="utf-8"))
    assert second[0] == first[0]
    assert [entry["file"] for entry in second] == ["a.parquet", "b.parquet"]

    ingest.save_raw(make_hourly_table().assign(hour=1), "a.parquet")
    with pytest.raises(ValueError, match="a.parquet"):
        ingest.save_manifest()
    assert json.loads((tmp_path / "MANIFEST.json").read_text()) == second


def test_a_deleted_raw_file_keeps_its_manifest_entry(tmp_path, monkeypatch):
    monkeypatch.setattr(ingest, "RAW_DIR", tmp_path)
    monkeypatch.setattr(ingest, "MANIFEST_PATH", tmp_path / "MANIFEST.json")
    path = ingest.save_raw(make_hourly_table(), "a.parquet")
    ingest.save_manifest()
    path.unlink()
    assert len(json.loads(ingest.save_manifest().read_text(encoding="utf-8"))) == 1
