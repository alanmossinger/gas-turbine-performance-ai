"""Tests for gtperf.documents."""

import pytest
from pypdf import PdfWriter

from gtperf import documents
from gtperf.documents import SITE_PLANS, pull_site_plans, read_pages


class Reply:
    """A stand-in for the web server's answer."""

    def __init__(self, content: bytes):
        self.content = content


def test_a_page_with_no_text_is_kept_so_page_numbers_stay_right(tmp_path):
    writer = PdfWriter()
    for _ in range(2):
        writer.add_blank_page(width=100, height=100)
    writer.write(tmp_path / "plan_a.pdf")
    pages = read_pages(tmp_path / "plan_a.pdf")
    assert list(pages["page"]) == [1, 2]
    assert set(pages["document"]) == {"plan_a"}


def test_files_on_disk_are_not_downloaded_again(tmp_path, monkeypatch):
    calls = []

    def fake_get(url, params, headers):
        calls.append(url)
        return Reply(b"%PDF-1.7")

    monkeypatch.setattr(documents, "RAW_DIR", tmp_path)
    monkeypatch.setattr(documents, "get_with_retry", fake_get)
    pull_site_plans()
    pull_site_plans()
    assert len(calls) == len(SITE_PLANS)


def test_an_error_page_is_not_saved_as_a_plan(tmp_path, monkeypatch):
    monkeypatch.setattr(documents, "RAW_DIR", tmp_path)
    monkeypatch.setattr(documents, "get_with_retry", lambda *_: Reply(b"<html>"))
    with pytest.raises(ValueError, match="not a PDF"):
        pull_site_plans()
    assert not list(tmp_path.rglob("*.pdf"))
