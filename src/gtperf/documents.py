"""A fixed library of public documents: utility site plans filed with the state."""

from pathlib import Path

import pandas as pd
from pypdf import PdfReader

from gtperf.config import INTERIM_DIR, RAW_DIR
from gtperf.ingest import get_with_retry, save_manifest

PLANS_URL = (
    "https://www.floridapsc.com/pscfiles/website-files/PDF/Utilities/"
    "Electricgas/TenYearSitePlans/2024/"
)
# Short document name -> file name on the Florida Public Service Commission site.
SITE_PLANS = {
    "duke_2024": "DEF-revised.pdf",
    "fpl_2024": "Florida Power and Light Company.pdf",
    "jea_2024": "JEA.pdf",
    "lakeland_2024": "Lakeland Electric.pdf",
    "seminole_2024": "Seminole Electric Cooperative.pdf",
    "tallahassee_2024": "City of Tallahassee.pdf",
    "tampa_electric_2024": "Tampa Electric Company - Revised.pdf",
}


def pull_site_plans() -> list[Path]:
    """Download each site plan to data/raw/; skip files already on disk."""
    folder = RAW_DIR / "site_plans"
    folder.mkdir(parents=True, exist_ok=True)
    paths = []
    for name, file_name in SITE_PLANS.items():
        path = folder / f"{name}.pdf"
        if not path.exists():
            content = get_with_retry(PLANS_URL + file_name, {}, {}).content
            if not content.startswith(b"%PDF"):
                raise ValueError(f"{file_name} is not a PDF.")
            path.write_bytes(content)
            print(f"saved {path.name}")
        paths.append(path)
    return paths


def read_pages(path: Path) -> pd.DataFrame:
    """One row per page. Plain mode, because layout mode skips rotated tables."""
    pages = PdfReader(path).pages
    text = [page.extract_text() for page in pages]
    table = pd.DataFrame({"page": range(1, len(text) + 1), "text": text})
    return table.assign(document=path.stem)[["document", "page", "text"]]


def save_pages(pages: pd.DataFrame) -> Path:
    """Write the document pages to the interim zone and return the file path."""
    path = INTERIM_DIR / "document_pages.parquet"
    pages.to_parquet(path, index=False)
    return path


def load_pages() -> pd.DataFrame:
    """Read the pages of every document in the library."""
    return pd.read_parquet(INTERIM_DIR / "document_pages.parquet")


if __name__ == "__main__":
    pages = pd.concat(map(read_pages, pull_site_plans()), ignore_index=True)
    print(f"manifest written: {save_manifest()}")
    print(f"saved {len(pages)} pages to {save_pages(pages)}")
