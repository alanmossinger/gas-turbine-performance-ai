"""Tests for the timing, with a stand-in that applies the rule of the Flow."""

import pytest
import test_requirements_sync as requirements

from gtperf.integration import requirements_sync as sync
from gtperf.integration import timing
from gtperf.simulators import erp

KEY = f"DEMO ERP|{timing.ORDER}-{timing.LINE}"
TARGET = "2027-10-01"


class TimedOrg(requirements.FakeOrg):
    """Blocks the project of the part when it arrives after the target date."""

    def __init__(self):
        super().__init__()
        self.links = {"DEMO ERP|Project|P-1006": "project 6"}
        self.confirmed, self.asked, self.broken_at = False, 0, None

    def query(self, text: str) -> dict:
        """The readiness of the project, or a link or requirement by its key."""
        if "Readiness__c" not in text:
            return super().query(text)
        self.asked += 1
        day = self.Project_Requirement__c.rows[KEY]["Expected_Date__c"]
        value = "Blocked" if day > TARGET else "Not assessed"
        if self.confirmed:
            value = "Ready"
        if self.asked == self.broken_at:
            value = "Not assessed"  # the Flow did not run
        return {"records": [{"Readiness__c": value}]}


@pytest.fixture
def org(monkeypatch, tmp_path):
    """A simulated ERP whose part for Unit 6 is in Salesforce already."""
    monkeypatch.setattr(erp, "ERP_PATH", tmp_path / "erp.db")
    monkeypatch.setattr(sync, "LOG_PATH", tmp_path / "log.parquet")
    monkeypatch.setattr(timing, "TIMING_PATH", tmp_path / "timing.csv")
    erp.start_orders([line for line in erp.MORE_LINES if line[0] == timing.ORDER])
    there = TimedOrg()
    sync.handle_messages(there, erp.read_outbox())
    return there


def test_each_repeat_blocks_the_project_and_puts_it_back(org):
    table = timing.measure(org, repeats=3)
    assert table["repeat"].tolist() == [1, 2, 3]
    assert (table["seconds"] >= 0).all()
    assert org.Project_Requirement__c.writes == 1 + 2 * 3
    assert erp.read_lines()[0]["expected_date"] == "2027-08-20"
    assert timing.readiness(org, "project 6") == "Not assessed"
    assert timing.save_timing(table).exists()
    assert "3 late parts" in timing.summary(table)


def test_a_project_that_is_not_blocked_stops_it_and_the_part_goes_back(org):
    org.broken_at = 4  # the second late move: 1 check, then late, back, late
    with pytest.raises(RuntimeError, match="Expected Blocked, found Not assessed"):
        timing.measure(org, repeats=3)
    assert erp.read_lines()[0]["expected_date"] == "2027-08-20"
    rows = org.Project_Requirement__c.rows
    assert rows[KEY]["Expected_Date__c"] == "2027-08-20"


def test_it_never_starts_from_another_state(org):
    before = len(erp.read_outbox())
    org.confirmed = True  # a person's confirmation must not be cleared by a test
    with pytest.raises(RuntimeError, match="Not assessed"):
        timing.measure(org)
    org.confirmed, org.links = False, {}
    with pytest.raises(RuntimeError, match="linked"):
        timing.measure(org)
    assert len(erp.read_outbox()) == before
    erp.change_line(timing.ORDER, timing.LINE, status="Met")
    with pytest.raises(RuntimeError, match="not open"):
        timing.measure(org)


def test_without_the_word_run_it_only_talks(monkeypatch, capsys):
    monkeypatch.setattr(timing, "start_crm", lambda: pytest.fail("signed in"))
    timing.main([])
    assert "Nothing was changed" in capsys.readouterr().out
    with pytest.raises(SystemExit):
        timing.main(["fast"])
