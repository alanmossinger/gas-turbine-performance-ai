"""Tests for gtperf.matching."""

import pandas as pd

from gtperf.matching import match_records

CRM = pd.DataFrame(
    [
        ("CRM-1", "Oxbarrow Power", "TAX-1"),
        ("CRM-2", "Oxbarrow Energy", "TAX-2"),
        ("CRM-3", "Velloway Power", "TAX-3"),
        ("CRM-4", "Velloway Power", "TAX-4"),  # same name, different company
    ],
    columns=["source_id", "name", "tax_id"],
)


def match_one(name: str, tax_id: str | None) -> tuple:
    """The CRM ID and the rule for one ERP record."""
    record = pd.DataFrame([{"source_id": "ERP-1", "name": name, "tax_id": tax_id}])
    result = match_records(record, CRM)
    return result.loc[0, "crm_id"], result.loc[0, "rule"]


def test_tax_id_wins_over_the_name():
    assert match_one("Oxbarrow Power", "TAX-2") == ("CRM-2", "tax_id")


def test_rewritten_name_is_found_without_a_tax_id():
    assert match_one("OXBARROW PWR INC", None) == ("CRM-1", "clean_name")


def test_two_customers_with_the_same_name_are_not_guessed():
    assert match_one("Velloway Power", None)[1] == "no match"


def test_unknown_tax_id_is_not_matched_by_name():
    assert match_one("Oxbarrow Power", "TAX-9")[1] == "no match"


def test_similar_name_is_not_a_match():
    assert match_one("OXBARROW GEN INC", None)[1] == "no match"
