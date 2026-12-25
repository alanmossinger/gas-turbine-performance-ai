"""Made-up CRM, ERP and project tables with planted errors and an answer key."""

from pathlib import Path

import pandas as pd

from gtperf.config import INTERIM_DIR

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
    "POWER": "PWR",
    "ENERGY": "ENGY",
    "UTILITIES": "UTIL",
    "GENERATION": "GEN",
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


def build_systems() -> tuple[dict[str, pd.DataFrame], pd.DataFrame]:
    """The three made-up systems, and one answer key that covers all of them."""
    truth = true_customers()
    crm = system_copy(truth, "CRM", seed=1).head(22)
    erp = add_duplicates(system_copy(truth, "ERP", seed=2), count=3, seed=5)
    erp = drop_tax_ids(rewrite_names(erp, 0.5, seed=3), 0.25, seed=4)
    projects = system_copy(truth, "PM", seed=6).head(16)
    projects = drop_tax_ids(rewrite_names(projects, 0.25, seed=7), 0.5, seed=8)
    copies = {"crm": crm, "erp": erp, "projects": projects}
    tables = {name: split_answer_key(copy)[0] for name, copy in copies.items()}
    keys = [split_answer_key(copy)[1] for copy in copies.values()]
    return tables, pd.concat(keys, ignore_index=True)


def save_systems(tables: dict[str, pd.DataFrame], key: pd.DataFrame) -> Path:
    """Write the systems to one folder and the answer key to a separate one."""
    folder = INTERIM_DIR / "synthetic"
    key_folder = INTERIM_DIR / "synthetic_key"
    for path in (folder, key_folder):
        path.mkdir(parents=True, exist_ok=True)
    for name, table in tables.items():
        table.to_parquet(folder / f"{name}.parquet", index=False)
    key.to_parquet(key_folder / "customers.parquet", index=False)
    return folder


if __name__ == "__main__":
    print(f"saved {save_systems(*build_systems())}")
