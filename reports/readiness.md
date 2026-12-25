# Data readiness

Hourly operation, 2019-01-01 to 2024-12-31. Written by `python -m gtperf.readiness_report`.

## Is the data fit for modeling?

**Fit for modeling, with the limits below.** Every check passed.

| Per unit | 56799-1 | 56799-2 |
|---|---|---|
| Running hours | 13,909 | 13,669 |
| Steady hours | 9,525 | 9,384 |
| Usable hours | 8,982 | 8,846 |
| Share of steady hours kept | 94.3% | 94.3% |
| Usable hours a year | 1,497 | 1,474 |
| Lowest year | 753 in 2019 | 1,265 in 2023 |

## Quality scores

Each score is the lowest result among the checks of that dimension, so one bad check cannot hide behind good ones.

| Dimension | 56799-1 | 56799-2 |
|---|---|---|
| Completeness | 100% | 100% |
| Uniqueness | 100% | 100% |
| Validity | 100% | 99.9% |
| Accuracy | 96.6% | 96% |
| Consistency | 100% | 100% |
| Timeliness | 100% | 100% |

## Checks

| Check | Dimension | 56799-1 | 56799-2 | Limit |
|---|---|---|---|---|
| Every hour is there | Completeness | 100% pass | 100% pass | 100% |
| Load and fuel are filled in when running | Completeness | 100% pass | 100% pass | 100% |
| No hour appears twice | Uniqueness | 100% pass | 100% pass | 100% |
| No negative load or fuel | Validity | 100% pass | 100% pass | 100% |
| Heat rate is not below 8,500, outside known faults | Validity | 100% pass | 99.9% pass | 99% |
| Fuel was measured, not filled in by EPA | Accuracy | 96.6% pass | 96% pass | 95% |
| Fuel meter was not in a known fault | Accuracy | 98.7% pass | 99.2% pass | 95% |
| No other day is over 5% below its normal heat rate | Accuracy | 100% pass | 100% pass | 100% |
| No load or fuel while off | Consistency | 100% pass | 100% pass | 100% |
| Clock change days have 24 hours | Consistency | 100% pass | 100% pass | 100% |
| Yearly totals match EPA's own | Consistency | 100% pass | 100% pass | 100% |
| Data reaches 2024-12-31 | Timeliness | 100% pass | 100% pass | 100% |

## The fuel meter fault

![Heat rate against normal, spring 2022](figures/stage4_fuel_meter_fault.png)

## Limits

- Usable hours are below the target of 1,500 a year: unit 1 has 1,497 and unit 2 has 1,474.
- Only gross load is known, not the power sold after the plant's own use.
- There are no sensors from inside the turbine, only stack and load data.
- A meter that reads too high looks the same as a worn turbine. These checks only catch readings that are too low.
- The fault dates were set by hand. The cause is not known.
- Unit 2 read 2 to 3% below normal from March to July 2022, around the fault. That can be weather, a real change or a smaller meter error.
- The pass limits were chosen for this project. They are not an industry standard.
- Steady means at least three full hours in a row, so short runs are left out.
- The data ends in 2024. It suits a study of the past, not live monitoring.
