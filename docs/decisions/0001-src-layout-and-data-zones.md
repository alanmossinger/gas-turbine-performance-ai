# 0001: Source layout and data zones

Status: accepted, 2026-12-17

## Context
Notebooks are good for showing results but hard to test and reuse. The project
pulls raw data from three public APIs and must be able to rebuild every result.

## Options considered
1. All logic in notebooks, with one data folder.
2. Logic in a package under `src/gtperf/`; data in raw, interim, processed zones.

## Choice
Option 2: a package under `src/gtperf/` and three data zones.

## Reason
- One version of each function, tested with pytest and imported by the
  notebooks, the API, and the agent.
- Raw data is never edited, so after a bug fix every later zone is rebuilt
  from raw with one command.

## Consequences
- Benefit: results can be reproduced, and analysis and production share code.
- Cost: more setup (`pip install -e .`, reload the notebook after a module
  changes) and disk space for three copies of the data.