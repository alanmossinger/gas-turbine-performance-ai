# Stage 1: data foundation

Built on 25 December 2026, in two parts. Approved by Alan.

## Part 1: hold a record back unless it is known to be good

| Problem found | What could happen | Now |
|---|---|---|
| A missing capacity or start year counted as "no conflict" | A record with a hole in it would be sent to the CRM as agreed | Marked "value not usable" and held back, even if someone approved it earlier |
| Zero, negative or infinite capacity, or a start year outside 1900 to 2024 | The same, or a false conflict | The same |
| The CRM load blocked two known bad statuses | Any new status would be sent | Only four known good statuses are sent. An empty operator or plant name is held back too |
| A unit with no match in the other source disappeared without a message | The total looked complete when it was not | Every unmatched generator is listed with the reason |
| A generator listed twice in EIA was reduced to one row | One of two different records would be picked | The comparison stops |
| The checksum list was rebuilt from the files each time | A changed raw file would get a new checksum | A changed file stops the run. The first entry is kept |

## Effect on the current data

| Measure | Before | After |
|---|---|---|
| Generators compared | 206 | 206 |
| Values that cannot be used | not checked | 0 |
| Generators ready for the CRM | 135 | 135 |
| Golden record | | Identical, every row and column |
| Turbine units with no EIA partner | not reported | **15 of 187** |
| Raw files that match their checksum | 28 of 28 | 28 of 28 |

The fixes changed no existing result. They protect the next data load.

## What the 206 generators leave out

EPA lists 210 units in Florida for 2023. Of these, 187 are turbine units and 23 are of other types,
such as boilers. The comparison covers 172 of the 187.

The other 15 units belong to 7 plants. Fourteen of them started in 2018 or later: the crosswalk has
no link for them. One 1989 unit has a link to an EIA plant number that is not in the 2024 file.
One more unit is only partly covered.

**So the golden record is not a complete list of Florida's turbines.** The newest large plants are
missing. Adding them needs a reviewed link for each unit, not a guess from the name.

**One known simplification.** A generator can be linked to several EPA units, as a steam turbine
fed by four gas turbines is. The comparison then uses the unit with the closest start year. For
one of the 41 such generators, the units would give different answers about the start year.

## Part 2: do planned gas turbines start on time?

72 monthly files from EIA, December 2020 to November 2026, 742 MB. Every file's title matches its
month and no two files are the same.

**17% of planned gas turbines ran by the first planned month, and 62% a year after it.** The full
answer, with its ranges and limits, is in [planned_projects.md](planned_projects.md).

| Check | Result |
|---|---|
| Same result from separate code that reads the Excel files directly | Yes: 632 turbines, 214 judged, all shares equal |
| A turbine both planned and operating in the last file | 0 |
| Planned dates already in the past when listed | 0 |
| Turbines that changed plant number before they started | 2, linked by hand after a check of owner, ID and date |
| Turbines that left the list with no known outcome | 9, of which 4 were due. Counted as not running |
| Turbines that started but were never on a planned list | 43 of 219 |

**One trap avoided.** A Massachusetts unit looked like a second rename. Both IDs were on the list
from the first month, so it is not one. It stays "outcome unknown".

## Reproduce

```
python -m gtperf.conflicts
python -m gtperf.baseline
python -m gtperf.eia860m
python -m gtperf.planned
python -m gtperf.schedule
python -m gtperf.schedule_report
pytest
```
