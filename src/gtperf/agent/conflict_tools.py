"""Read-only tools for investigating a conflict, and the log of every call."""

import json
from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path
from threading import Lock

import pandas as pd

from gtperf.config import INTERIM_DIR
from gtperf.conflicts import compare_generators
from gtperf.documents import load_pages
from gtperf.master_data import load_registry_sources
from gtperf.resolving import load_exceptions

LOG_PATH = INTERIM_DIR / "agent" / "tool_calls.jsonl"
LOG_LOCK = Lock()  # one case at a time reads or writes the log

# EIA prime mover code -> words the agent cannot misread.
PRIME_MOVERS = {
    "GT": "gas turbine, simple cycle",
    "CT": "gas turbine in a combined cycle",
    "CA": "steam turbine in a combined cycle",
    "CS": "gas and steam turbine on one shaft",
}
EVIDENCE = [
    "eia_generator_id",
    "prime_mover",
    "epa_mw",
    "nameplate_mw",
    "summer_capacity_mw",
    "winter_capacity_mw",
    "power_factor",
    "epa_start_year",
    "eia_operating_year",
]


@lru_cache(maxsize=1)
def load_generators() -> pd.DataFrame:
    """Every matched Florida generator with its EPA and EIA values, read once."""
    return compare_generators(load_registry_sources())


def to_records(table: pd.DataFrame) -> list[dict]:
    """Table rows as plain dictionaries, with empty cells as None."""
    words = table["prime_mover"].replace(PRIME_MOVERS)
    return json.loads(table.assign(prime_mover=words).to_json(orient="records"))


def get_case(case_id: str) -> dict:
    """One conflict: which fields disagree, and the EPA and EIA values."""
    cases = load_exceptions()
    case = cases[cases["case_id"] == case_id]
    if case.empty:
        raise ValueError(f"No case with ID {case_id!r}.")
    columns = ["case_id", "plant_name", "issue", "epa_units", *EVIDENCE]
    return to_records(case[columns])[0]


def list_plant_generators(case_id: str) -> list[dict]:
    """All matched generators at the case's plant, to compare with the case."""
    get_case(case_id)  # stops here when the case does not exist
    plant_id = int(case_id.split("-")[0])
    generators = load_generators()
    plant = generators[generators["eia_plant_id"] == plant_id]
    return to_records(plant[["eia_block", *EVIDENCE]])


MAX_PAGES = 8  # search results returned at once
MAX_LINES = 4  # matching lines shown for each page


def search_documents(words: str) -> dict:
    """Pages that contain every word, with the lines where the words appear."""
    wanted = words.lower().split()
    if not wanted:
        raise ValueError("Give at least one word to search for.")
    pages = load_pages()
    text = pages["text"].str.lower()
    found = pages[[all(word in page for word in wanted) for page in text]]
    results = []
    for row in found.head(MAX_PAGES).itertuples():
        lines = [line.strip()[:200] for line in row.text.splitlines()]
        hits = [line for line in lines if any(w in line.lower() for w in wanted)]
        hits.sort(key=lambda line: -sum(w in line.lower() for w in wanted))
        page = {"document": row.document, "page": row.page, "lines": hits[:MAX_LINES]}
        results.append(page)
    return {"pages_found": len(found), "pages": results}


def read_document_page(document: str, page: int) -> dict:
    """The full text of one page."""
    pages = load_pages()
    found = pages[(pages["document"] == document) & (pages["page"] == page)]
    if found.empty:
        names = ", ".join(pages["document"].unique())
        raise ValueError(f"No page {page} in {document!r}. Documents: {names}.")
    return {"document": document, "page": page, "text": found["text"].iloc[0]}


TOOLS = {
    "get_case": get_case,
    "list_plant_generators": list_plant_generators,
    "search_documents": search_documents,
    "read_document_page": read_document_page,
}


def call_tool(
    name: str,
    inputs: dict,
    log_path: Path = LOG_PATH,
    run_id: str = "",
    tools: dict = TOOLS,
) -> dict:
    """Run one tool and log the call. A bad request returns an error, not a crash."""
    try:
        if name not in tools:
            raise ValueError(f"No tool named {name!r}.")
        answer = {"result": tools[name](**inputs)}
    except (TypeError, ValueError) as error:
        answer = {"error": str(error)}
    now = datetime.now(UTC).isoformat(timespec="seconds")
    call = {"run_id": run_id, "time": now, "tool": name, "inputs": inputs}
    log_path.parent.mkdir(parents=True, exist_ok=True)
    with LOG_LOCK, log_path.open("a", encoding="utf-8") as log:
        log.write(json.dumps(call | answer) + "\n")
    return answer


def load_run(run_id: str, log_path: Path = LOG_PATH) -> list[dict]:
    """Every logged call from one run of the agent."""
    if not log_path.exists():
        return []
    with LOG_LOCK:
        lines = log_path.read_text(encoding="utf-8").splitlines()
    calls = [json.loads(line) for line in lines]
    return [call for call in calls if call.get("run_id") == run_id]
