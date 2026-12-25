# Data dictionary

One name, one unit and one meaning for each column, across the whole project.

## Naming rules

1. Lowercase words joined by underscores: `gross_load_mw`.
2. A column with a unit ends in that unit: `_mw`, `_mmbtu`, `_lb`, `_short_tons`, `_deg`, `_c`.
3. An ID says who gave it: `epa_unit_id`, `eia_generator_id`. IDs are text, even when they look
   like numbers, because some contain letters (`GT101`). EPA and EIA plant IDs are the exception:
   both agencies use whole numbers.
4. A source column is renamed once, when it leaves the raw zone. Raw files keep their own names.

## Keys

| Table | One row is | Key |
|---|---|---|
| Unit registry | one EPA unit | `epa_plant_id` + `epa_unit_id` |
| Golden record | one EIA generator | `generator_key` |
| Hourly operation | one unit in one hour | `epa_plant_id` + `epa_unit_id` + `date` + `hour` |
| Hourly weather | one plant in one hour | `epa_plant_id` + `time_utc` |
| Planned generators | one planned generator in one monthly list | `plant_id` + `generator_id` + `month` |
| Planned turbines | one planned gas turbine | `plant_id` + `generator_id` |

The SQL tables use one short key for a unit: `unit_key`, for example `56799-1`. It is the EPA plant
ID and unit ID joined by a hyphen.

EPA and EIA number the same machines differently, and one EPA unit can feed several EIA
generators. Always use the plant ID with the unit ID: "unit 1" exists at many plants.

## Unit registry

File: `data/interim/unit_registry.parquet`. Built by `src/gtperf/master_data.py`.

| Column | Unit | Meaning | Source |
|---|---|---|---|
| `epa_plant_id` | | EPA's plant number | EPA |
| `epa_unit_id` | | EPA's unit name inside the plant | EPA |
| `plant_name` | | Plant name | EPA |
| `latitude_deg` | degrees | Plant latitude | EPA |
| `longitude_deg` | degrees | Plant longitude; negative is west | EPA |
| `commercial_operation_date` | date | Start of commercial operation, as EPA reports it | EPA |
| `epa_generator_id` | | EPA's name for the generator | Crosswalk |
| `eia_plant_id` | | EIA's plant number | Crosswalk |
| `eia_generator_id` | | EIA's generator name inside the plant | Crosswalk |
| `match_type` | | How the crosswalk made the link | Crosswalk |
| `link_type` | | EPA units to EIA generators: one-to-one, one-to-many, many-to-one or many-to-many | Calculated |
| `operator_id` | | EIA's number for the operating company | EIA-860 |
| `operator` | | Name of the operating company | EIA-860 |
| `prime_mover` | | Machine type: `GT` simple cycle gas turbine, `CT` gas turbine in a combined cycle, `CA` steam turbine in a combined cycle | EIA-860 |
| `eia_block` | | Code shared by the generators of one combined cycle; empty for simple cycle | EIA-860 |
| `primary_fuel` | | Main fuel; `NG` is natural gas | EIA-860 |
| `nameplate_mw` | MW | Maximum rated output on the generator's nameplate | EIA-860 |
| `summer_capacity_mw` | MW | Net output the unit can hold in summer | EIA-860 |
| `winter_capacity_mw` | MW | Net output the unit can hold in winter | EIA-860 |
| `power_factor` | | MW divided by MVA, from the nameplate | EIA-860 |
| `eia_operating_year` | year | Year commercial operation began, as EIA reports it | EIA-860 |
| `eia_operating_month` | month | Month commercial operation began, 1 to 12 | EIA-860 |

## Golden record

File: `data/interim/golden_record.parquet`. Built by `src/gtperf/golden_record.py`.

| Column | Unit | Meaning | Source |
|---|---|---|---|
| `generator_key` | | EIA plant and generator, for example `676-5ST`. Also the external ID in the CRM | Calculated |
| `plant_name` | | Plant name | EPA |
| `operator_id` | | EIA's number for the operating company | EIA-860 |
| `operator` | | Name of the operating company | EIA-860 |
| `capacity_mw` | MW | Trusted nameplate capacity. EIA's value, unless a person chose EPA's | EIA-860 or EPA |
| `epa_capacity_mw` | MW | EPA's capacity, kept for comparison | EPA |
| `start_year` | year | Trusted year commercial operation began | EIA-860 or EPA |
| `epa_start_year` | year | EPA's start year, kept for comparison | EPA |
| `capacity_status` | | `no conflict`, `in conflict`, `undecided`, `EIA value kept`, `EPA value used` or `both right` | Decision log |
| `start_year_status` | | The same words, for the start year | Decision log |

## Hourly operation

Files: `data/raw/epa/hourly/`, one per plant and year, with EPA's names. The checked table with the
standard names is `data/interim/unit_hours.parquet`, built by `src/gtperf/readiness.py`.
It is saved only if it keeps the data contract in `src/gtperf/contracts.py`.

| Column | Unit | Meaning | EPA column |
|---|---|---|---|
| `epa_plant_id` | | EPA's plant number | `facilityId` |
| `epa_unit_id` | | EPA's unit name inside the plant | `unitId` |
| `date` | date | Day, in local standard time all year | `date` |
| `hour` | hour | Hour the row starts, 0 to 23, in local standard time all year | `hour` |
| `operating_time_h` | hours | Part of the hour the unit ran, 0 to 1 | `opTime` |
| `gross_load_mw` | MW | **Average** output **while running**, before the plant's own use. Empty when the unit is off | `grossLoad` |
| `heat_input_mmbtu` | mmBtu | Fuel energy burned, **total for the hour** | `heatInput` |
| `co2_short_tons` | short tons | CO2 emitted, total for the hour | `co2Mass` |
| `nox_lb` | lb | NOx emitted, total for the hour | `noxMass` |
| `nox_rate_lb_per_mmbtu` | lb/mmBtu | NOx per unit of fuel energy | `noxRate` |
| `heat_input_flag`, `nox_rate_flag` | | `Measured`, `Substitute` (EPA filled a gap), or both | `heatInputMeasureFlg`, `noxRateMeasureFlg` |

Calculated from these:

| Column | Unit | Formula |
|---|---|---|
| `gross_energy_mwh` | MWh | `gross_load_mw` x `operating_time_h` |
| `heat_rate_btu_per_kwh` | Btu/kWh | `heat_input_mmbtu` x 1,000 / `gross_energy_mwh` |

Added by the readiness checks:

| Column | Meaning |
|---|---|
| `state` | `off`, `starting`, `steady` or `shutting down`. Steady means this hour and the hours on both sides ran in full |
| `issue` | Why a running hour cannot be used to judge efficiency. Empty when there is no problem |
| `fit_for_model` | True for a steady hour with no issue |

| Issue | Rule |
|---|---|
| `fuel meter fault` | The day is listed in `METER_FAULTS` in `config.py`. EPA marked these readings `Measured`, but the heat rate was 8 to 38% below normal for the load (March to May 2022) |
| `impossible heat rate` | Below 8,500 Btu/kWh |
| `fuel not measured` | EPA filled in the fuel reading, for all or part of the hour |
| `burning oil` | CO2 per unit of fuel is above 0.062 short tons/mmBtu. Natural gas is 0.059 and diesel oil 0.081 |

An hour with two problems shows the first one in this order. No hour is deleted.

**Never divide heat input by load directly.** Load is an average while running, and heat input
is a total. They only match in full hours. For hours when a Greenland unit ran 18 minutes or
less, the direct division gives a median of 2,971 Btu/kWh, which would mean more than 100%
efficiency (100% is 3,412). The formula above gives 16,067, which is believable for a start-up. In
full hours both give 10,461.

## Hourly weather

Files: `data/raw/open_meteo/hourly/`, one per plant and year.

| Column | Unit | Meaning | Open-Meteo column |
|---|---|---|---|
| `time_utc` | date and time | Hour, in UTC | `time` |
| `air_temperature_c` | °C | Air temperature 2 m above the ground | `temperature_2m` |
| `relative_humidity_pct` | % | Relative humidity 2 m above the ground | `relative_humidity_2m` |
| `surface_pressure_hpa` | hPa | Air pressure at ground level | `surface_pressure` |

Operation is in local standard time and weather is in UTC. Florida's Eastern time zone is 5
hours behind UTC all year in standard time, so the weather is shifted before the two are joined.

## Planned turbines

File: `data/processed/planned_turbines.parquet`, built from the monthly EIA-860M files. Dates are
whole months, stored as a number: year times 12, plus the month minus 1. Subtracting two of them gives
the months between.

| Column | Unit | Meaning |
|---|---|---|
| `plant_id`, `generator_id` | | EIA's IDs, as on the planned list |
| `capacity_mw` | MW | Nameplate capacity on the last planned list |
| `first_stage` | | EIA's stage when first listed, from `(P)` planned to `(TS)` construction complete |
| `first_listed`, `last_listed` | month | First and last monthly list with this turbine |
| `first_plan`, `last_plan` | month | Planned start date on those two lists |
| `started` | month | Month commercial operation began; empty if it has not |
| `outcome` | | `started`, `still planned`, `canceled or postponed`, or `outcome unknown` |
| `group` | | On the first list (December 2020), or added later |

## How the units were checked

On the Greenland hours from 2019 to 2024:

- CO2 divided by heat input is 0.0594 per mmBtu. That is natural gas in short tons.
- NOx rate times heat input equals the NOx mass, so NOx mass is in pounds.
- Load is empty in every hour the unit was off, and never empty when it ran.
- Load times operating time adds up to the energy in EPA's own annual totals: 1,840,538 MWh for
  unit 1 over the six years.

**Two ways to count hours.** Unit 1 ran for at least part of 13,909 hours, which adds up to 12,800
hours of running time. The unit screening uses the first count. The SQL tables add up the second.
