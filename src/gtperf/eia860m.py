"""Monthly EIA-860M workbooks: download the ones listed on EIA's page.

python -m gtperf.eia860m downloads every month from FIRST_MONTH to LAST_MONTH that is
not on disk yet. The workbooks are kept exactly as EIA published them.
"""

import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urljoin

import pandas as pd

from gtperf.config import FIRST_MONTH, LAST_MONTH, RAW_DIR
from gtperf.ingest import get_with_retry, save_manifest

PAGE = "https://www.eia.gov/electricity/data/eia860m/"
FOLDER = RAW_DIR / "eia860m"
LINK = re.compile(r'href="([^"]*/)?([a-z]+)_generator(\d{4})\.xlsx"', re.IGNORECASE)
DOWNLOADS = 3  # at the same time, to stay polite to a public server


def find_links(html: str) -> dict[str, str]:
    """Month, such as 2024-03, -> the address of its workbook on the page."""
    links = {}
    for found in LINK.finditer(html):
        month = pd.to_datetime(f"{found[2]} {found[3]}", format="%B %Y")
        address = found[0].removeprefix('href="').removesuffix('"')
        links.setdefault(f"{month:%Y-%m}", urljoin(PAGE, address))
    return links


def wanted_months() -> list[str]:
    """Every month of the project's history, oldest first."""
    months = pd.period_range(FIRST_MONTH, LAST_MONTH, freq="M")
    return [str(month) for month in months]


def save_workbook(month: str, content: bytes) -> Path:
    """Write one workbook under its final name only when it is complete."""
    if not content.startswith(b"PK"):  # every xlsx file is a zip file
        raise ValueError(f"{month} is not an Excel workbook")
    FOLDER.mkdir(parents=True, exist_ok=True)
    path = FOLDER / f"{month}.xlsx"
    part = path.with_suffix(".part")
    part.write_bytes(content)
    return part.replace(path)


def download_missing() -> list[str]:
    """Download the months that are not on disk; stop if EIA does not list one."""
    links = find_links(get_with_retry(PAGE, params={}, headers={}).text)
    unlisted = [month for month in wanted_months() if month not in links]
    if unlisted:
        raise ValueError(f"Not on EIA's page: {', '.join(unlisted)}")
    todo = [m for m in wanted_months() if not (FOLDER / f"{m}.xlsx").exists()]

    def download(month: str) -> None:
        reply = get_with_retry(links[month], params={}, headers={})
        save_workbook(month, reply.content)
        print(f"saved {month}", flush=True)
        time.sleep(0.5)

    with ThreadPoolExecutor(DOWNLOADS) as pool:
        list(pool.map(download, todo))
    return todo


if __name__ == "__main__":
    print(f"downloaded {len(download_missing())} workbooks to {FOLDER}")
    print(f"manifest written: {save_manifest()}")
