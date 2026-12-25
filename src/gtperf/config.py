"""One place for paths, the project units, and the date range."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
# Git does not keep empty folders, so a fresh copy of the project has none of these.
for folder in (INTERIM_DIR, PROCESSED_DIR):
    folder.mkdir(parents=True, exist_ok=True)
REPORTS_DIR = PROJECT_ROOT / "reports"
MANIFEST_PATH = RAW_DIR / "MANIFEST.json"


STATE = "FL"
YEARS = range(2019, 2025)  # 2019 to 2024; the end of a range is excluded

# Plants in the project, by EPA facility ID. Thin slice: the Greenland sister pair.
FACILITIES = {56799: "Greenland Energy Center"}


# Plant location for weather pulls, from EPA unit attributes (FL_2023).
PLANT_COORDS = {56799: (30.1603, -81.5164)}  # (latitude, longitude) in degrees

# Registry snapshots: one year each of EPA unit attributes and EIA-860 generators.
EPA_REGISTRY_YEAR = 2023  # the year notebook 01 screened units with
EIA860_YEAR = 2024  # last year in YEARS; plant attributes change slowly

# Monthly EIA-860M files: planned generators and their expected start dates.
FIRST_MONTH, LAST_MONTH = "2020-12", "2026-11"
# Planned under one plant number, built under another. Checked by hand: same owner, same
# generator IDs, and they started in the month last planned (Lauderdale, Dania Beach 7).
MOVED_GENERATORS = {(613, "7GT1"): (65978, "7GT1"), (613, "7GT2"): (65978, "7GT2")}

# Unit screening (decision 0002): keep units averaging at least this many hours a year.
MIN_MEAN_HOURS = 1500

# Master data conflicts: when EPA and EIA differ enough to need a look.
MAX_CAPACITY_GAP = 0.05  # share of the EIA nameplate capacity
MIN_START_YEAR_GAP = 2  # years
FIRST_START_YEAR = 1900  # an earlier start year is an error, not an old machine

# Rule that explains a conflict. Chosen while labelling the Florida cases.
MVA_TOLERANCE = 0.005  # EPA value x power factor against the EIA nameplate

# Data readiness: when an hour of operation cannot be used to judge efficiency.
MIN_HEAT_RATE = 8500  # Btu/kWh; below this a simple cycle unit is not believable
MAX_HEAT_RATE = 20_000  # Btu/kWh; above this a steady hour is not believable
MAX_LOAD_MW = 250  # well above the 195 MW these units have reached
MAX_GAS_CO2 = 0.062  # short tons per mmBtu; natural gas is 0.059, diesel oil 0.081
MAX_DAILY_GAP = 0.05  # a day this far below the unit's normal heat rate is suspect
MIN_STEADY_HOURS = 1500  # usable steady hours a year each unit should have
TIME_ZONE = "America/New_York"  # only used to find the days when clocks change
# Days when the fuel reading was wrong but EPA marked it "Measured": plant, unit, first
# day, last day. Found by comparing each day with the unit's normal heat rate at the
# same load. Unit 1 read 37% low; unit 2 read 8 to 12% low, then 38% low.
METER_FAULTS = [
    (56799, "1", "2022-03-25", "2022-04-15"),
    (56799, "2", "2022-04-13", "2022-05-02"),
]
