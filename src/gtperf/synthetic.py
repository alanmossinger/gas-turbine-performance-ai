"""Made-up CRM, ERP and project tables with planted errors and an answer key."""

import pandas as pd

FAMILIES = ["Brinefall", "Fenwright", "Marlstone", "Oxbarrow", "Quillmarsh", "Velloway"]
BUSINESSES = ["Power", "Energy", "Utilities", "Generation"]


def true_customers() -> pd.DataFrame:
    """The real customers, one row each. Matching never gets to see this table."""
    names = [f"{family} {business}" for family in FAMILIES for business in BUSINESSES]
    numbers = range(1, len(names) + 1)
    return pd.DataFrame(
        {
            "enterprise_id": [f"CUST-{n:03d}" for n in numbers],
            "name": names,
            "tax_id": [f"TAX-{n:05d}" for n in numbers],
            "state": "FL",
        }
    )


def system_copy(truth: pd.DataFrame, system: str, seed: int) -> pd.DataFrame:
    """One system's copy of the customers, in its own order and with its own IDs."""
    copy = truth.sample(frac=1, random_state=seed).reset_index(drop=True)
    first = 10001
    copy.insert(0, "source_id", [f"{system}-{first + n}" for n in range(len(copy))])
    return copy


SHORT_FORMS = {
    "POWER": "PWR", "ENERGY": "ENGY", "UTILITIES": "UTIL", "GENERATION": "GEN"
}


def rewrite_names(copy: pd.DataFrame, share: float, seed: int) -> pd.DataFrame:
    """Write a share of the names the ERP way: capitals, short forms, and INC."""
    chosen = copy.sample(frac=share, random_state=seed).index
    names = copy.loc[chosen, "name"].str.upper().replace(SHORT_FORMS, regex=True)
    changed = copy.copy()
    changed.loc[chosen, "name"] = names + " INC"
    return changed


def drop_tax_ids(copy: pd.DataFrame, share: float, seed: int) -> pd.DataFrame:
    """Empty a share of the tax IDs, as if nobody had typed them in."""
    chosen = copy.sample(frac=share, random_state=seed).index
    changed = copy.copy()
    changed.loc[chosen, "tax_id"] = None
    return changed


def add_duplicates(copy: pd.DataFrame, count: int, seed: int) -> pd.DataFrame:
    """Enter some customers a second time, each with a new ID from the same system."""
    again = copy.sample(n=count, random_state=seed)
    system, last = copy["source_id"].iloc[-1].split("-")
    again["source_id"] = [f"{system}-{int(last) + n}" for n in range(1, count + 1)]
    return pd.concat([copy, again], ignore_index=True)


def split_answer_key(copy: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """The table that matching may see, and the true ID of every record in it."""
    visible = copy.drop(columns="enterprise_id")
    key = copy[["source_id", "enterprise_id"]]
    return visible, key
