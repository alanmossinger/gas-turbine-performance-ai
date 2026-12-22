"""Tests for gtperf.synthetic."""

import pandas as pd

from gtperf import synthetic as syn


def test_tables_do_not_show_the_true_id():
    tables, _ = syn.build_systems()
    for table in tables.values():
        assert "enterprise_id" not in table.columns


def test_answer_key_covers_every_record_once():
    tables, key = syn.build_systems()
    records = pd.concat(tables.values())["source_id"]
    assert key["source_id"].is_unique
    assert sorted(records) == sorted(key["source_id"])


def test_same_data_on_every_run():
    first, first_key = syn.build_systems()
    second, second_key = syn.build_systems()
    pd.testing.assert_frame_equal(first_key, second_key)
    for name in first:
        pd.testing.assert_frame_equal(first[name], second[name])


def test_planted_errors_are_there():
    tables, key = syn.build_systems()
    true_id = key.set_index("source_id")["enterprise_id"]
    customers = {name: t["source_id"].map(true_id) for name, t in tables.items()}
    assert customers["erp"].duplicated().sum() == 3
    assert len(set(customers["erp"]) - set(customers["crm"])) == 2
    assert tables["erp"]["tax_id"].isna().any()
    assert tables["erp"]["name"].str.endswith(" INC").any()


def test_answer_key_is_saved_in_its_own_folder(tmp_path, monkeypatch):
    monkeypatch.setattr(syn, "INTERIM_DIR", tmp_path)
    folder = syn.save_systems(*syn.build_systems())
    assert sorted(p.stem for p in folder.iterdir()) == ["crm", "erp", "projects"]
    assert (tmp_path / "synthetic_key" / "customers.parquet").exists()
