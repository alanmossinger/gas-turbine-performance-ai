"""Match ERP and project records to CRM customers with rules, safest rule first."""

import pandas as pd

from gtperf.config import INTERIM_DIR

SYSTEMS = ["crm", "erp", "projects"]


def load_systems() -> dict[str, pd.DataFrame]:
    """Read the made-up systems. The answer key is not read here."""
    folder = INTERIM_DIR / "synthetic"
    return {name: pd.read_parquet(folder / f"{name}.parquet") for name in SYSTEMS}


def match_by(records: pd.DataFrame, crm: pd.DataFrame, column: str) -> pd.Series:
    """The CRM ID for each record, when exactly one CRM customer has the same value."""
    unique = crm.dropna(subset=[column]).drop_duplicates(column, keep=False)
    lookup = unique.set_index(column)["source_id"]
    return records[column].map(lookup)


ABBREVIATIONS = {
    "PWR": "POWER",
    "ENGY": "ENERGY",
    "UTIL": "UTILITIES",
    "GEN": "GENERATION",
}
RULES = ("tax_id", "name", "clean_name")  # safest first


def clean_names(names: pd.Series) -> pd.Series:
    """Names in one common form: capitals, full words, no INC at the end."""
    cleaned = names.str.upper().str.removesuffix(" INC")
    for short, full in ABBREVIATIONS.items():
        cleaned = cleaned.str.replace(rf"\b{short}\b", full, regex=True)
    return cleaned


def match_records(
    records: pd.DataFrame, crm: pd.DataFrame, rules: tuple[str, ...] = RULES
) -> pd.DataFrame:
    """Each record's CRM ID and the rule that found it; the rest stay "no match"."""
    records = records.assign(clean_name=clean_names(records["name"]))
    crm = crm.assign(clean_name=clean_names(crm["name"]))
    result = records[["source_id"]].assign(crm_id=None, rule="no match")
    for rule in rules:
        found = match_by(records, crm, rule)
        if rule != "tax_id":  # an unknown tax ID is a question for a person
            found = found.where(records["tax_id"].isna())
        new = result["crm_id"].isna() & found.notna()
        result.loc[new, "crm_id"] = found[new]
        result.loc[new, "rule"] = rule
    return result
