# 0003: Store raw data as Parquet, one file per source, plant or state, and year

Status: accepted, 2026-12-19

## Context
Four public sources arrive in three formats: JSON from the EPA and Open-Meteo APIs,
CSV for the EPA-EIA crosswalk, and Excel inside a ZIP for EIA-860. Later stages read
the raw zone many times, need correct column types, and must run unchanged on
Databricks in Phase 2. The ingest must skip what is already on disk, and the raw
zone is never edited.

## Options considered
1. Keep each source's own format (JSON, CSV, Excel).
2. Convert everything to CSV.
3. Convert everything to Parquet, one file per source, plant (or state), and year.
4. Parquet in partition folders (facility=56799/year=2023/).
5. Load everything into a database instead of files.

## Choice
Option 3. Paths look like epa/hourly/56799_2023.parquet and
open_meteo/hourly/56799_2023.parquet; single national files (crosswalk, EIA-860)
get one file each.

## Reason
- Parquet stores column types, so IDs read as text stay text and numbers stay
  numbers. CSV would make every reader guess the types again.
- Parquet compresses by column: the 22 MB EIA-860 ZIP became 1 MB, and one
  plant-year of hourly data (17,520 rows) is 111 KB. All raw data is 2.9 MB.
- One file per plant and year keeps the incremental load simple: skip-if-present
  works on file names, and re-pulling one revised year replaces one file only.
- Pandas, DuckDB, and Spark on Databricks all read Parquet directly, so the Phase 2
  port needs no conversion step.
- Option 4 adds folder logic that pays off only at much larger scale. A database
  (option 5) needs a server and breaks the rule that raw is a copy of the source.

## Consequences
- Raw files are not readable without a tool; MANIFEST.json gives the overview.
- At hundreds of plants, many small files slow down reads (the small-file problem).
  Partition folders (option 4) or compacting files would then be needed.
- The source's original file is not kept (the parsed table is stored, not the ZIP
  or the JSON). The URL, pull time, and checksum in the manifest record what was
  received.
