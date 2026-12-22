"""Rules that explain a conflict between EPA and EIA, or leave it for the agent.

Answers: "A" keep the EIA value, "C" both values are right, "D" cannot decide.
"""

from pathlib import Path

import pandas as pd

from gtperf.config import INTERIM_DIR, MIN_START_YEAR_GAP, MVA_TOLERANCE


def load_exceptions() -> pd.DataFrame:
    """Read the work list written by conflicts.py."""
    return pd.read_parquet(INTERIM_DIR / "exceptions.parquet")


def close_to(value: pd.Series, target: pd.Series, tolerance: float) -> pd.Series:
    """Whether each value is within the tolerance, as a share of the target."""
    return (value - target).abs() <= tolerance * target


def answer_capacity(cases: pd.DataFrame) -> pd.DataFrame:
    """Keep EIA when the EPA value is MVA instead of MW.

    A seasonal rating is not used as a reason: EPA values fall within 2% of the
    summer or winter rating about as often by chance.
    """
    in_mw = cases["epa_mw"] * cases["power_factor"]
    mva = close_to(in_mw, cases["nameplate_mw"], MVA_TOLERANCE)
    result = cases[["case_id"]].assign(field="capacity", answer="D", rule="none")
    result.loc[mva, ["answer", "rule"]] = ["A", "MVA, not MW"]
    return result


def answer_start_year(cases: pd.DataFrame) -> pd.DataFrame:
    """Both are right when EPA's year belongs to a steam turbine's gas turbines."""
    steam = cases["prime_mover"] == "CA"
    gas_year = cases["gas_turbine_year_gap"] < MIN_START_YEAR_GAP
    result = cases[["case_id"]].assign(field="start_year", answer="D", rule="none")
    result.loc[steam & gas_year, ["answer", "rule"]] = ["C", "two turbines, two dates"]
    return result


def apply_rules(cases: pd.DataFrame) -> pd.DataFrame:
    """One answer for each field in conflict; a case can have two."""
    capacity = cases[cases["issue"].str.contains("capacity")]
    year = cases[cases["issue"].str.contains("start_year")]
    answers = [answer_capacity(capacity), answer_start_year(year)]
    return pd.concat(answers).sort_values(["case_id", "field"], ignore_index=True)


def open_fields(case_id: str) -> list[str]:
    """The fields of one case that the rules left undecided."""
    cases = load_exceptions()
    answers = apply_rules(cases[cases["case_id"] == case_id])
    fields = answers.loc[answers["answer"] == "D", "field"].tolist()
    if not fields:
        raise ValueError(f"The rules left nothing open for case {case_id!r}.")
    return fields


def save_answers(answers: pd.DataFrame) -> Path:
    """Write the rules' answers to the interim zone and return the file path."""
    path = INTERIM_DIR / "rule_answers.parquet"
    answers.to_parquet(path, index=False)
    return path


if __name__ == "__main__":
    answers = apply_rules(load_exceptions())
    print(answers.groupby(["field", "answer", "rule"]).size().to_string())
    print(f"saved {len(answers)} answers to {save_answers(answers)}")
