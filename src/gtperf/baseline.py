"""Recompute every headline number from the local files: python -m gtperf.baseline

Writes reports/evidence_ledger.csv. It reads local files only: no network and no paid
calls. The Salesforce numbers come from the last run of integration/crm_check.py.
"""

import hashlib
import json
import subprocess
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from gtperf.agent.evaluate import RUNS_PATH
from gtperf.agent.review_queue import load_queue
from gtperf.config import (
    INTERIM_DIR,
    MANIFEST_PATH,
    PROJECT_ROOT,
    RAW_DIR,
    REPORTS_DIR,
)
from gtperf.conflicts import (
    compare_generators,
    epa_generators,
    find_exceptions,
    unmatched_generators,
    unusable_values,
)
from gtperf.decisions import final_answers, load_decisions
from gtperf.integration.crm import build_accounts, ready_to_send
from gtperf.integration.crm_check import RESULT_PATH
from gtperf.master_data import UNIT_KEY, load_registry_sources
from gtperf.resolving import apply_rules
from gtperf.rule_proposals import RULE_RUN
from gtperf.schedule import due_turbines, load_turbines
from gtperf.scoring import compare_agent, load_labels, score_answers, score_rules

PUBLIC, SIMULATED = "PUBLIC-OBSERVED", "SIMULATED"
PRACTICE_ORG = "LIVE-PRACTICE-ORG"
FIELD = ["case_id", "field"]


def conflict_counts(
    generators: pd.DataFrame, queue: pd.DataFrame, decisions: pd.DataFrame
) -> dict[str, tuple[int, int]]:
    """How many, and out of how many, for each step of the conflict work."""
    cases = find_exceptions(generators)
    fields = cases["issue"].str.split(" + ", regex=False).explode()
    current = queue[queue["status"] != "replaced"]
    by_rule = current["run_id"].str.startswith(RULE_RUN)
    ruled = len(current[by_rule].drop_duplicates(FIELD))
    studied = len(current[~by_rule].drop_duplicates(FIELD))
    final = final_answers(decisions)["final_answer"]
    settled, undecided = int((final != "D").sum()), int((final == "D").sum())
    gaps = generators[["capacity_gap", "start_year_gap"]]
    return {
        "Generators with a conflict": (len(cases), len(generators)),
        "Generators with no conflict found": (
            len(generators) - len(cases),
            len(generators),
        ),
        "Generators with a value that cannot be used": (
            int(unusable_values(generators).any(axis=1).sum()),
            len(generators),
        ),
        "Fields in conflict": (len(fields), gaps.size),
        "Conflicts answered by a rule": (ruled, len(fields)),
        "Conflicts studied by the agent": (studied, len(fields) - ruled),
        "Conflicts not studied yet": (len(fields) - ruled - studied, len(fields)),
        "Conflicts settled by a person": (settled, len(fields)),
        "Conflicts a person left undecided": (undecided, len(fields)),
        "Decisions that changed a value": (int((final == "B").sum()), len(final)),
    }


def matching_files() -> tuple[int, int]:
    """Raw files whose content has the checksum in the manifest."""
    manifest = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
    same = 0
    for entry in manifest:
        path = RAW_DIR / entry["file"]
        if path.exists():
            found = hashlib.sha256(path.read_bytes()).hexdigest()
            same += found == entry["sha256"]
    return same, len(manifest)


def answer_scores() -> list[tuple]:
    """The 15 test labels, scored with the rules alone and with the agent's help."""
    generators = compare_generators(load_registry_sources())
    rules = apply_rules(find_exceptions(generators))
    labels = load_labels("test")
    latest = compare_agent(labels, load_queue()).set_index(FIELD)["answer"]
    both = rules.set_index(FIELD)["answer"]
    left = both[both == "D"].index
    both.update(latest[latest.index.isin(left)].dropna())
    rows = []
    for name, answers in {
        "rules": rules,
        "rules and agent": both.rename("answer").reset_index(),
    }.items():
        score = score_answers(answers, labels, "draft_with_documents")
        note = (
            f"{score['wrong']} wrong, {score['undecided_but_solvable']} missed. Few "
            "labels, one reviewer, drafted with AI help"
        )
        source = "florida_labels.csv, review_queue.parquet"
        metric = f"Test answers right, {name}"
        rows.append((metric, score["right"], score["labels"], source, note))
    return rows


def salesforce_rows() -> pd.DataFrame:
    """What the last read-only check found in the practice org."""
    check = pd.read_csv(RESULT_PATH, index_col="object")
    rows = []
    for name, row in check.iterrows():
        note = f"Read back on {row['checked_on']}"
        same = row["values compared"] - row["different values"]
        kept = row["expected"] - row["missing"]
        rows += [
            (f"{name} records found in Salesforce", kept, row["expected"], note),
            (f"{name} values that match", same, row["values compared"], note),
        ]
    table = pd.DataFrame(rows, columns=["metric", "value", "out_of", "note"])
    return table.assign(source="crm_check.csv", evidence=PRACTICE_ORG)


def planned_start_rows(turbines: pd.DataFrame) -> list[tuple]:
    """How many planned gas turbines ran by the first planned date, and a year later."""
    due = due_turbines(turbines, int(turbines["last_listed"].max()))
    late = due["started"] - due["first_plan"]
    source, note = "eia860m", "U.S. gas turbines due by November 2025"
    return [
        (name, int((late <= months).sum()), len(due), source, note)
        for name, months in [
            ("Planned turbines running by the first date", 0),
            ("Planned turbines running a year after it", 12),
        ]
    ]


def measure() -> pd.DataFrame:
    """One row per number: the value, what it is out of, its source, and its limits."""
    sources = load_registry_sources()
    generators = compare_generators(sources)
    units = epa_generators(sources["epa"]).groupby(UNIT_KEY).size()
    unmatched = unmatched_generators(sources).groupby(UNIT_KEY).size()
    lost = units[unmatched.reindex(units.index) == units]
    decisions, queue = load_decisions(), load_queue()
    golden = pd.read_parquet(INTERIM_DIR / "golden_record.parquet")
    hours = pd.read_parquet(INTERIM_DIR / "unit_hours.parquet")
    runs = pd.read_parquet(RUNS_PATH)
    ready = ready_to_send(golden)
    matching = score_rules().iloc[-1]
    steady = int((hours["state"] == "steady").sum())
    known = int(matching["right"] + matching["missed"])
    scope = "Florida generators found in EPA 2023, EIA-860 2024 and the crosswalk"

    files = matching_files()
    rows = [("Raw files that match their checksum", *files, "MANIFEST.json", "")]
    rows.append(
        (
            "EPA turbine units with no EIA partner",
            len(lost),
            len(units),
            "epa, eia860, crosswalk",
            "Not in the 206 generators. The crosswalk misses most units from 2018 on",
        )
    )
    counts = conflict_counts(generators, queue, decisions)
    source = "epa, eia860, crosswalk, review_queue, decisions"
    rows += [(name, *count, source, scope) for name, count in counts.items()]
    rows += [
        ("Generators ready for the CRM", len(ready), len(golden), "golden_record", ""),
        (
            "Operators ready for the CRM",
            len(build_accounts(ready)),
            "",
            "golden_record",
            "Public operators, not customers",
        ),
        *answer_scores(),
        (
            "Mean agent cost per run (USD)",
            round(runs["cost_usd"].mean(), 3),
            "",
            "runs.parquet",
            f"{len(runs)} runs, {runs['cost_usd'].sum():.2f} USD in all, with repeats",
        ),
        (
            "Steady hours fit for modeling",
            int(hours["fit_for_model"].sum()),
            steady,
            "unit_hours.parquet",
            "Two units at one plant, 2019 to 2024",
        ),
    ]
    rows += planned_start_rows(load_turbines())
    table = pd.DataFrame(rows, columns=["metric", "value", "out_of", "source", "note"])
    table["evidence"] = PUBLIC
    made_up = [
        ("Customer matches found", int(matching["right"]), known, "synthetic", ""),
        (
            "Wrong customer matches",
            int(matching["wrong"]),
            int(matching["records"]),
            "synthetic",
            "",
        ),
    ]
    extra = pd.DataFrame(made_up, columns=table.columns[:5]).assign(evidence=SIMULATED)
    extra["note"] = "Invented customers. Not an accuracy on real records"
    everything = pd.concat([table, extra, salesforce_rows()], ignore_index=True)
    everything["value"] = everything["value"].map("{:g}".format)
    return everything


def save_ledger(table: pd.DataFrame) -> Path:
    """Stamp each row with the date and commit, and write the ledger."""
    command = ["git", "rev-parse", "--short", "HEAD"]
    commit = subprocess.run(  # empty outside a git checkout
        command, cwd=PROJECT_ROOT, capture_output=True, text=True, check=False
    )
    order = ["metric", "value", "out_of", "evidence", "source", "note"]
    ledger = table[order].assign(
        checked_on=datetime.now(UTC).date().isoformat(), commit=commit.stdout.strip()
    )
    path = REPORTS_DIR / "evidence_ledger.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    ledger.to_csv(path, index=False)
    return path


if __name__ == "__main__":
    table = measure()
    print(table[["metric", "value", "out_of", "evidence"]].to_string(index=False))
    print(f"saved {save_ledger(table)}")
