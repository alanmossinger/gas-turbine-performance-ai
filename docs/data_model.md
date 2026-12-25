# Data model

The SQL database in `data/processed/warehouse.duckdb`, built by `src/gtperf/warehouse.py` from
the files in [`sql/tables`](../sql/tables). Every column is explained in the
[data dictionary](data_dictionary.md).

## Diagram

A star schema: one table of measurements, described by the tables around it.

```mermaid
erDiagram
    dim_plant ||--|{ dim_unit : "has"
    dim_unit ||--o{ fact_unit_hour : "runs in"
    dim_date ||--|{ fact_unit_hour : "contains"

    dim_plant {
        bigint epa_plant_id PK
        varchar plant_name
        varchar operator_id
        varchar operator
        double latitude_deg
        double longitude_deg
    }
    dim_unit {
        varchar unit_key PK
        bigint epa_plant_id FK
        varchar epa_unit_id
        varchar eia_generator_id
        varchar prime_mover
        double nameplate_mw
    }
    dim_date {
        date date PK
        int year
        int quarter
        int month
        boolean is_weekend
    }
    fact_unit_hour {
        varchar unit_key PK, FK
        date date PK, FK
        int hour PK
        double operating_time_h
        double gross_load_mw
        double gross_energy_mwh
        double heat_input_mmbtu
        double nox_lb
        varchar state
        varchar issue
        boolean fit_for_model
    }
```

The main columns are shown. `PK` is the primary key and `FK` points to another table.

## The grain

**One row of `fact_unit_hour` is one unit in one hour, in local standard time.**

Every measurement in the table must fit that sentence. A daily total or a plant-level value
belongs in a different table.

## How the design protects the numbers

- **No duplicates.** An hour that appears twice for a unit stops the build.
- **No orphans.** An hour whose unit is not in the registry stops the build.
- **No lost rows.** The build fails if the table has fewer rows than the checked hourly table.
- **Problem hours are marked, not deleted.** `issue` says what is wrong with an hour, and
  `fit_for_model` marks the hours that can be used to judge efficiency.
- **Heat rate is not stored.** It is a ratio, and ratios cannot be added or averaged safely.
  The table keeps fuel and energy, and each query divides the totals.

## What can change over time

| Attribute | Can it change? | What should happen |
|---|---|---|
| Plant operator | Yes, when a plant is sold | Keep history: old hours belong to the old operator |
| Nameplate capacity | Yes, after an upgrade | Keep history: old hours are judged against the old capacity |
| Summer and winter capacity | Yes, it is reported every year | Keep history |
| Prime mover | Rarely, when a simple cycle unit becomes combined cycle | Keep history: heat rates before and after are not comparable |
| Plant name | Yes | Overwrite: only the label changes |
| Latitude and longitude | Only to correct an error | Overwrite |
| Plant and unit ID | Should never change | Treat a change as a new unit, and link the two |

"Overwrite" is a type 1 slowly changing dimension. "Keep history" is type 2: each version gets
its own row with dates. A plant sold on 1 July 2023 would look like this (made-up names):

| `plant_version` | `epa_plant_id` | `operator` | `valid_from` | `valid_to` |
|---|---|---|---|---|
| 1 | 99999 | First Power | 2011-01-14 | 2023-06-30 |
| 2 | 99999 | Second Power | 2023-07-01 | |

Each hour then joins to the version that was valid on its date.

**What is built today:** no history. The registry is one snapshot, from EIA-860 for 2024 and EPA
for 2023, so all hours from 2019 on carry the current attributes. That is enough to compare two
sister units, but not to report by operator or to judge a unit before an upgrade. Adding history
means loading EIA-860 for every year.
