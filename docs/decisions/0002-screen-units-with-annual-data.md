# 0002: Screen units with annual data, using mean operating hours

Status: accepted, 2026-12-17

## Context
The EPA API allows about 1,000 calls per hour, and one unit-year of hourly data
takes 18 calls. Florida has 71 natural gas combustion turbines. Simple-cycle
units run mostly in hot years, so their hours swing widely from year to year.

## Options considered
1. Pull hourly data for all 71 units, then screen.
2. Annual totals; at least 1,500 operating hours in every year 2019-2024.
3. Annual totals; mean of at least 1,500 hours over 2019-2024, all six years reported.
4. Use combined cycle units instead.

## Choice
Option 3: seven simple-cycle units at three plants: Greenland Energy Center 1
and 2, Vandolah GT101 to GT401, Brandy Branch 1.

## Reason
- Six API calls screen every unit; hourly calls go only to units that will be used.
- Option 2 leaves one unit and no sister pair, so the Stage 12 A/B test is impossible.
- Simple cycle keeps heat rate clean; combined cycle load may miss the steam share.

## Consequences
- Some years are thin (lowest: 855 hours), so models must handle uneven years.
- Operating hours include start-up and shut-down hours. Steady-state hours are
  checked in the hourly data, and a unit can still be dropped there.