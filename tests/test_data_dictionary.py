"""The data dictionary must name exactly the columns the code produces."""

import re

from gtperf.config import PROJECT_ROOT
from gtperf.golden_record import FIELDS, GOLDEN_COLUMNS
from gtperf.master_data import CROSSWALK_COLUMNS, EIA_COLUMNS, EPA_COLUMNS

TEXT = (PROJECT_ROOT / "docs" / "data_dictionary.md").read_text(encoding="utf-8")


def documented(section: str) -> list[str]:
    """Column names in the first column of one section's table."""
    body = TEXT.split(f"\n## {section}\n")[1].split("\n## ")[0]
    return re.findall(r"^\| `(\w+)` \|", body, flags=re.MULTILINE)


def test_every_registry_column_is_documented_once():
    renamed = [EPA_COLUMNS, CROSSWALK_COLUMNS, EIA_COLUMNS]
    columns = {name for columns in renamed for name in columns.values()}
    names = documented("Unit registry")
    assert sorted(names) == sorted(columns | {"link_type"})


def test_every_golden_record_column_is_documented_once():
    status = [f"{field}_status" for field in FIELDS]
    assert documented("Golden record") == [*GOLDEN_COLUMNS.values(), *status]
