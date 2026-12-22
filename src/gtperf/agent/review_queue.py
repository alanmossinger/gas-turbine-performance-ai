"""The review queue: checked proposals from the agent, waiting for a person."""

import operator
import re
from datetime import UTC, datetime
from pathlib import Path
from threading import Lock

import pandas as pd

from gtperf.agent.conflict_tools import load_run
from gtperf.config import INTERIM_DIR
from gtperf.resolving import open_fields

QUEUE_PATH = INTERIM_DIR / "agent" / "review_queue.parquet"
QUEUE_LOCK = Lock()  # one case at a time changes the queue
WAITING = "waiting for review"
ANSWERS = ["A", "B", "C", "D"]
COLUMNS = [
    "run_id",
    "time",
    "case_id",
    "field",
    "answer",
    "reason",
    "calculations",
    "quotes",
    "status",
]

NUMBER = r"\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?"
CALCULATION = re.compile(rf"\s*({NUMBER})\s*([-+*/])\s*({NUMBER})\s*=\s*({NUMBER})\s*")
OPERATIONS = {
    "+": operator.add,
    "-": operator.sub,
    "*": operator.mul,
    "/": operator.truediv,
}
UNIT_FACTORS = {100.0, 1000.0}  # percent, and kW to MW


def load_queue() -> pd.DataFrame:
    """Read the queue; it is empty before the first proposal."""
    if not QUEUE_PATH.exists():
        return pd.DataFrame(columns=COLUMNS)
    return pd.read_parquet(QUEUE_PATH)


def save_queue(queue: pd.DataFrame) -> Path:
    """Write the queue and return the file path."""
    QUEUE_PATH.parent.mkdir(parents=True, exist_ok=True)
    queue.to_parquet(QUEUE_PATH, index=False)
    return QUEUE_PATH


def to_number(text: str) -> float:
    """'69,900' -> 69900.0"""
    return float(text.replace(",", ""))


def numbers_in(text: str) -> set[float]:
    """Every number in a text. Digits inside a name such as CT3A do not count."""
    found = re.findall(rf"(?<![\w.])(?:{NUMBER})", text.replace("_", " "))
    return {to_number(number) for number in found}


def values_in(result: object) -> list[str]:
    """Every single value inside a tool result, as text."""
    if isinstance(result, dict):
        result = list(result.values())
    if isinstance(result, list):
        return [value for item in result for value in values_in(item)]
    return [str(result)]


def check_calculation(calculation: str, known: set[float]) -> float:
    """Redo one calculation, such as '268.4 * 0.85 = 228.1', and return its result."""
    match = CALCULATION.fullmatch(calculation)
    if not match:
        raise ValueError(f"Write {calculation!r} like this: 268.4 * 0.85 = 228.1")
    left, sign, right, stated = match.groups()
    unknown = {to_number(left), to_number(right)} - known
    if unknown:
        raise ValueError(f"No tool returned {sorted(unknown)} in {calculation!r}.")
    if sign == "/" and to_number(right) == 0:
        raise ValueError(f"{calculation!r} divides by zero.")
    result = OPERATIONS[sign](to_number(left), to_number(right))
    decimals = len(stated.partition(".")[2])
    if abs(result - to_number(stated)) > 0.5 * 10**-decimals + 1e-9:
        raise ValueError(f"{calculation!r} is wrong: the result is {result:.4f}.")
    return to_number(stated)


def check_quote(document: str, page: int, quote: str, results: list) -> None:
    """Stop unless the quote is on that page, as the tools returned it in this run."""
    answers = [result for result in results if isinstance(result, dict)]
    pages = [found for answer in answers for found in answer.get("pages", [answer])]
    text = " ".join(
        value
        for found in pages
        if (found.get("document"), found.get("page")) == (document, page)
        for value in values_in(found)
    )
    wanted = " ".join(quote.split()).lower()
    if not wanted or wanted not in " ".join(text.split()).lower():
        raise ValueError(f"{quote!r} was not returned from {document} page {page}.")


def add_to_queue(row: dict) -> None:
    """Add one proposal; it replaces an older one that is still waiting."""
    queue = load_queue()
    same = (queue["case_id"] == row["case_id"]) & (queue["field"] == row["field"])
    if (same & (queue["run_id"] == row["run_id"])).any():
        raise ValueError(f"You already proposed an answer for {row['field']}.")
    queue.loc[same & (queue["status"] == WAITING), "status"] = "replaced"
    save_queue(pd.concat([queue, pd.DataFrame([row])], ignore_index=True))


def propose_change(
    run_id: str,
    case_id: str,
    field: str,
    answer: str,
    reason: str,
    calculations: list[str],
    quotes: list[dict],
) -> dict:
    """Check one proposal and add it to the queue. The registry is never touched."""
    if field not in open_fields(case_id):
        raise ValueError(f"{field!r} is not open in case {case_id}.")
    if answer not in ANSWERS:
        raise ValueError(f"The answer must be one of {ANSWERS}.")
    if not reason.strip():
        raise ValueError("Give a reason.")
    results = [record["result"] for record in load_run(run_id) if "result" in record]
    known = UNIT_FACTORS | numbers_in(" ".join(values_in(results)))
    for calculation in calculations:
        known.add(check_calculation(calculation, known))
    unknown = numbers_in(reason) - known
    if unknown:
        raise ValueError(
            f"No tool returned {sorted(unknown)}. Remove each one, or show how you "
            "got it in calculations."
        )
    for quote in quotes:
        check_quote(**quote, results=results)

    row = {
        "run_id": run_id,
        "time": datetime.now(UTC).isoformat(timespec="seconds"),
        "case_id": case_id,
        "field": field,
        "answer": answer,
        "reason": reason,
        "calculations": "\n".join(calculations),
        "quotes": "\n".join(
            f"{q['document']} page {q['page']}: {q['quote']}" for q in quotes
        ),
        "status": WAITING,
    }
    with QUEUE_LOCK:
        add_to_queue(row)
    return {"saved": field}
