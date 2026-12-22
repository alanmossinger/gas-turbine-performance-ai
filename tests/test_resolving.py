"""Tests for gtperf.resolving."""

import pandas as pd
import pytest

from gtperf import resolving
from gtperf.resolving import apply_rules, open_fields


def answer(**changes) -> list[str]:
    """The rules' answers for one case no rule can explain, plus the given changes."""
    case = {
        "case_id": "1-004",
        "issue": "capacity",
        "prime_mover": "CA",
        "epa_mw": 130.0,
        "nameplate_mw": 100.0,
        "summer_capacity_mw": 80.0,
        "winter_capacity_mw": 90.0,
        "power_factor": 0.85,
        "gas_turbine_year_gap": 5,
    }
    return list(apply_rules(pd.DataFrame([case | changes]))["answer"])


def test_a_conflict_no_rule_explains_is_left_undecided():
    assert answer() == ["D"]
    assert answer(issue="start_year") == ["D"]


def test_a_value_equal_to_a_seasonal_rating_is_not_enough():
    assert answer(epa_mw=80.0) == ["D"]
    assert answer(epa_mw=90.0) == ["D"]


def test_mva_in_the_epa_field_keeps_eia():
    assert answer(epa_mw=117.6) == ["A"]  # 117.6 x 0.85 = 99.96
    assert answer(epa_mw=117.6, power_factor=0.90) == ["D"]
    assert answer(epa_mw=117.6, power_factor=None) == ["D"]


def test_steam_turbine_with_its_gas_turbines_date_has_two_right_years():
    assert answer(issue="start_year", gas_turbine_year_gap=1) == ["C"]
    assert answer(issue="start_year", gas_turbine_year_gap=2) == ["D"]
    assert answer(issue="start_year", gas_turbine_year_gap=None) == ["D"]
    assert answer(issue="start_year", gas_turbine_year_gap=1, prime_mover="CT") == ["D"]


def test_a_case_with_two_conflicts_gets_two_answers():
    both = answer(issue="capacity + start_year", gas_turbine_year_gap=0)
    assert both == ["D", "C"]


def test_only_the_fields_no_rule_answered_are_open(monkeypatch):
    case = {
        "issue": "capacity + start_year",
        "prime_mover": "CA",
        "epa_mw": 130.0,
        "nameplate_mw": 100.0,
        "power_factor": 0.85,
    }
    rows = [
        case | {"case_id": "1-1", "gas_turbine_year_gap": 0},
        case | {"case_id": "1-2", "gas_turbine_year_gap": 9},
        case | {"case_id": "1-3", "gas_turbine_year_gap": 0, "issue": "start_year"},
    ]
    monkeypatch.setattr(resolving, "load_exceptions", lambda: pd.DataFrame(rows))
    assert open_fields("1-1") == ["capacity"]
    assert open_fields("1-2") == ["capacity", "start_year"]
    for case_id in ("1-3", "no such case"):
        with pytest.raises(ValueError, match="nothing open"):
            open_fields(case_id)
