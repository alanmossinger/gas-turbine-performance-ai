"""One place for paths, the project units, and the date range."""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = PROJECT_ROOT / "data"
RAW_DIR = DATA_DIR / "raw"
INTERIM_DIR = DATA_DIR / "interim"
PROCESSED_DIR = DATA_DIR / "processed"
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

# Unit screening (decision 0002): keep units averaging at least this many hours a year.
MIN_MEAN_HOURS = 1500

# Master data conflicts: when EPA and EIA differ enough to need a look.
MAX_CAPACITY_GAP = 0.05  # share of the EIA nameplate capacity
MIN_START_YEAR_GAP = 2  # years

# Rule that explains a conflict. Chosen while labelling the Florida cases.
MVA_TOLERANCE = 0.005  # EPA value x power factor against the EIA nameplate

# Data readiness: when an hour of operation cannot be used to judge efficiency.
MIN_HEAT_RATE = 8500  # Btu/kWh; below this a simple cycle unit is not believable
MAX_GAS_CO2 = 0.062  # short tons per mmBtu; natural gas is 0.059, diesel oil 0.081
# Days when the fuel reading was wrong but EPA marked it "Measured": plant, unit, first
# day, last day. Found by comparing each day with the unit's normal heat rate at the
# same load. Unit 1 read 37% low; unit 2 read 8 to 12% low, then 38% low.
METER_FAULTS = [
    (56799, "1", "2022-03-25", "2022-04-15"),
    (56799, "2", "2022-04-13", "2022-05-02"),
]
