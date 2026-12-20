## The concept: diagram levels

Architects draw a system at several zoom levels, like map scales. The common naming comes from the C4 model:

Level	Shows	In this project
1. Context	The whole system as one box: who uses it, and which outside systems it talks to	EPA, EIA and weather go in; analysts and engineers get answers
2. Container	The separately runnable parts and data stores inside that box	Ingest job, data zones, API service, agent
3. Component	The modules inside one container	ingest.py, master_data.py, readiness.py …


# Architecture

## Level 1: Context

```mermaid
flowchart LR
    EPA[EPA CAMPD API] --> GT[Gas turbine performance system]
    EIA[EIA 860 + EPA-EIA crosswalk] --> GT
    WX[Open-Meteo weather API] --> GT
    GT --> U[Analyst or plant engineer]
```


## Level 2: Containers

```mermaid
flowchart LR
    ING[Ingest job] --> RAW[(raw zone: Parquet + MANIFEST.json)]
    RAW --> SCR[Screening] --> REP[(reports)]
    RAW --> CLEAN[Clean and check job] --> INT[(interim zone)]
    INT --> FEAT[Feature job] --> PROC[(processed zone)]
    PROC --> TRAIN[Training job] --> REG[(Model store)]
    REG --> API[Prediction API] --> AG[AI agent]
```

# Decision record 0001

Why decision records exist: a diagram shows what the system looks like. A decision record shows why, and which alternatives were turned down. A year from now, nobody remembers why the code lives in src/; the record does. In an interview, "here are the decisions I recorded and the options I rejected" shows judgment, not just output.

The usual format is an ADR (architecture decision record): a short file with a number, written once and never rewritten. If the decision changes, you write a new record that replaces it.


## Change log
- 2026-12-17: Level 1 context and Level 2 containers drafted. See decision 0001.
- 2026-12-19: Screening step and reports store added; manifest shown as part of the raw zone. Schema check, retries and skip-if-present stay inside the ingest job (component level). See decision 0003.