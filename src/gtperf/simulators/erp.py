"""A simulated ERP: order lines, and an outbox of messages for other systems.

python -m gtperf.simulators.erp start                        creates the first orders
python -m gtperf.simulators.erp more                         orders of 5 more projects
python -m gtperf.simulators.erp show                         prints the order lines
python -m gtperf.simulators.erp move PO-1001 10 2027-06-21   a part gets a new date
python -m gtperf.simulators.erp arrive PO-1001 10            a part has arrived

Everything here is SIMULATED. It keeps its own small SQLite database, because it plays
another company system. The project's own tables stay in Parquet. An order line and its
message are saved in one transaction, so there is never a change without its message.
"""

import json
import sqlite3
import sys
from contextlib import closing
from datetime import UTC, date, datetime

from gtperf.config import INTERIM_DIR

ERP_PATH = INTERIM_DIR / "simulated_erp.db"
SOURCE_SYSTEM = "DEMO ERP"
TABLES = """
CREATE TABLE IF NOT EXISTS order_line (
    order_id TEXT, line INTEGER, project_id TEXT, description TEXT, supplier TEXT,
    price_usd REAL, expected_date TEXT, status TEXT, version INTEGER,
    PRIMARY KEY (order_id, line)
);
CREATE TABLE IF NOT EXISTS outbox (
    position INTEGER PRIMARY KEY AUTOINCREMENT, message TEXT NOT NULL
);
"""
A, B = "DEMO Supplier A", "DEMO Supplier B"
FIRST_LINES = [
    ("PO-1001", 10, "P-1001", "Combustion liner set", A, 410_000.0, "2027-05-10"),
    ("PO-1001", 20, "P-1001", "Transition piece set", B, 280_000.0, "2027-05-10"),
]
# For the dashboard: parts on time, close to the target date of their project, and late.
MORE_LINES = [
    ("PO-1002", 10, "P-1002", "Compressor blade set", A, 350_000.0, "2027-05-14"),
    ("PO-1003", 10, "P-1003", "Fuel nozzle set", B, 190_000.0, "2027-07-08"),
    ("PO-1004", 10, "P-1004", "Turbine blade set", A, 620_000.0, "2027-09-10"),
    ("PO-1004", 20, "P-1004", "Seal kit", B, 45_000.0, "2027-06-30"),
    ("PO-1005", 10, "P-1005", "Rotor bearing set", A, 130_000.0, "2027-09-06"),
    ("PO-1006", 10, "P-1006", "Combustion liner set", A, 410_000.0, "2027-08-20"),
]


def open_erp() -> sqlite3.Connection:
    """Open the simulated ERP and create its tables the first time."""
    erp = sqlite3.connect(ERP_PATH)
    erp.row_factory = sqlite3.Row
    erp.executescript(TABLES)
    return erp


def write_message(erp: sqlite3.Connection, order_id: str, line: int) -> None:
    """Put the current state of one line in the outbox. Price and supplier stay here."""
    row = erp.execute(
        "SELECT * FROM order_line WHERE order_id = ? AND line = ?", (order_id, line)
    ).fetchone()
    message = {
        "message_id": f"{order_id}-{line}-v{row['version']}",
        "sent_at": datetime.now(UTC).isoformat(timespec="milliseconds"),
        "source_system": SOURCE_SYSTEM,
        "project_id": row["project_id"],
        "order_id": order_id,
        "line": line,
        "description": row["description"],
        "expected_date": row["expected_date"],
        "status": row["status"],
        "version": row["version"],
    }
    erp.execute("INSERT INTO outbox (message) VALUES (?)", (json.dumps(message),))


def start_orders(lines: list[tuple] = FIRST_LINES) -> int:
    """Create the order lines that are not there yet, each with its message."""
    created = 0
    with closing(open_erp()) as erp, erp:
        for line in lines:
            new = erp.execute(
                "INSERT OR IGNORE INTO order_line "
                "VALUES (?, ?, ?, ?, ?, ?, ?, 'Open', 1)",
                line,
            )
            if new.rowcount == 1:
                write_message(erp, line[0], line[1])
                created += 1
    return created


def change_line(
    order_id: str, line: int, expected: str | None = None, status: str | None = None
) -> None:
    """Change one line, raise its version, and write the message, all or nothing."""
    if expected:
        date.fromisoformat(expected)  # stops on a date that does not exist
        status = status or "Open"  # a part with a new date is still to come
    with closing(open_erp()) as erp, erp:
        changed = erp.execute(
            "UPDATE order_line SET version = version + 1, "
            "expected_date = COALESCE(?, expected_date), status = COALESCE(?, status) "
            "WHERE order_id = ? AND line = ?",
            (expected, status, order_id, line),
        )
        if changed.rowcount != 1:
            raise ValueError(f"No order line {order_id} {line}.")
        write_message(erp, order_id, line)


def read_lines() -> list[dict]:
    """Every order line, with the fields that never leave the ERP."""
    with closing(open_erp()) as erp:
        return [dict(row) for row in erp.execute("SELECT * FROM order_line")]


def read_outbox() -> list[dict]:
    """Every message, oldest first."""
    with closing(open_erp()) as erp:
        rows = erp.execute("SELECT message FROM outbox ORDER BY position")
        return [json.loads(row["message"]) for row in rows]


if __name__ == "__main__":
    match sys.argv[1:]:
        case ["start"]:
            print(f"created {start_orders()} order lines")
        case ["more"]:
            print(f"created {start_orders(MORE_LINES)} order lines")
        case ["move", order, number, day]:
            change_line(order, int(number), expected=day)
        case ["arrive", order, number]:
            change_line(order, int(number), status="Met")
        case ["show"]:
            pass
        case _:
            sys.exit(__doc__)
    for item in read_lines():
        print(
            f"{item['order_id']} {item['line']} | {item['description']} | "
            f"{item['expected_date']} | {item['status']} | version {item['version']}"
        )
    print(f"{len(read_outbox())} messages in the outbox")
