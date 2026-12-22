"""Tests for gtperf.master_data."""

import pandas as pd

from gtperf.master_data import GENERATOR_KEY, UNIT_KEY, add_link_type


def test_link_type_looks_at_all_generators_of_a_unit():
    links = pd.DataFrame(
        [
            (1, "A", 1, "GT1"),  # own generator
            (1, "B", 1, "GT2"),  # own generator, and shares ST with C
            (1, "B", 1, "ST"),
            (1, "C", 1, "ST"),  # only the shared one
            (1, "D", 1, "GT3"),  # two generators of its own
            (1, "D", 1, "GT4"),
        ],
        columns=UNIT_KEY + GENERATOR_KEY,
    )
    units = add_link_type(links).drop_duplicates(UNIT_KEY)
    assert list(units["link_type"]) == [
        "one-to-one",
        "many-to-many",
        "many-to-one",
        "one-to-many",
    ]
