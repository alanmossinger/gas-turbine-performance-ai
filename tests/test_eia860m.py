"""Tests for gtperf.eia860m."""

import pytest

from gtperf import eia860m


def test_links_on_the_page_become_months():
    html = (
        '<a href="xls/november_generator2026.xlsx">N</a>'
        '<a href="/electricity/data/eia860m/archive/xls/march_generator2024.xlsx">M</a>'
        '<a href="archive/xls/energy_source_codes_prime_mover.xlsx">codes</a>'
    )
    assert eia860m.find_links(html) == {
        "2026-11": f"{eia860m.PAGE}xls/november_generator2026.xlsx",
        "2024-03": f"{eia860m.PAGE}archive/xls/march_generator2024.xlsx",
    }


def test_the_history_has_72_months():
    months = eia860m.wanted_months()
    assert (len(months), months[0], months[-1]) == (72, "2020-12", "2026-11")


def test_only_an_excel_file_is_saved(tmp_path, monkeypatch):
    monkeypatch.setattr(eia860m, "FOLDER", tmp_path)
    with pytest.raises(ValueError, match="2024-03"):
        eia860m.save_workbook("2024-03", b"<html>Service unavailable</html>")
    assert list(tmp_path.iterdir()) == []
    eia860m.save_workbook("2024-03", b"PK workbook")
    assert [path.name for path in tmp_path.iterdir()] == ["2024-03.xlsx"]
