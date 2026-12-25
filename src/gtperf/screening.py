"""Screen candidate units against the selection rules in decision 0002."""

from pathlib import Path

import pandas as pd

from gtperf.config import MIN_MEAN_HOURS, REPORTS_DIR, STATE, YEARS


def screening_reason(n_years: int, mean_hours: float) -> str:
    """Plain-language reason a unit was kept or dropped."""
    if n_years < len(YEARS):
        return f"dropped: reported in {n_years} of {len(YEARS)} years"
    if mean_hours < MIN_MEAN_HOURS:
        return f"dropped: mean {mean_hours:.0f} h/year, below {MIN_MEAN_HOURS}"
    return f"kept: mean {mean_hours:.0f} h/year, all {len(YEARS)} years reported"


def screen_units(annual: pd.DataFrame) -> pd.DataFrame:
    """One row per natural gas combustion turbine: hours per year, mean, kept, reason."""
    is_gas_ct = (annual["unitType"] == "Combustion turbine") & annual[
        "primaryFuelInfo"
    ].str.contains("Natural Gas", na=False)
    hours = annual[is_gas_ct].pivot_table(
        index=["facilityName", "facilityId", "unitId"],
        columns="year",
        values="countOpTime",
    )
    hours["n_years"] = hours[list(YEARS)].notna().sum(axis=1)
    hours["mean_hours"] = hours[list(YEARS)].mean(axis=1)
    hours["kept"] = (hours["n_years"] == len(YEARS)) & (
        hours["mean_hours"] >= MIN_MEAN_HOURS
    )
    hours["reason"] = [
        screening_reason(n, m) for n, m in zip(hours["n_years"], hours["mean_hours"])
    ]
    return hours.sort_values("mean_hours", ascending=False)


def save_screening_report(table: pd.DataFrame) -> Path:
    """Write the screening table, with a reason per unit, to reports/unit_screening.md."""
    lines = [
        "# Unit screening",
        "",
        f"Natural gas combustion turbines in {STATE}, {YEARS[0]}-{YEARS[-1]}, from EPA annual data.",
        (
            f"Rule (decision 0002): all {len(YEARS)} years reported and a mean of at least "
            f"{MIN_MEAN_HOURS} operating hours a year. {table['kept'].sum()} of {len(table)} units kept."
        ),
        "",
        "| Plant | EPA ID | Unit | Years | Mean h/year | Result |",
        "|---|---:|---|---:|---:|---|",
    ]
    for (plant, facility_id, unit_id), row in table.iterrows():
        unit = unit_id.replace("*", r"\*")  # some EPA unit IDs start with **
        lines.append(
            f"| {plant} | {facility_id} | {unit} | {row['n_years']} "
            f"| {row['mean_hours']:.0f} | {row['reason']} |"
        )
    path = REPORTS_DIR / "unit_screening.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path
