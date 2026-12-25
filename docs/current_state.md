# Current state

What exists on 25 December 2026, before the enterprise stages begin. The numbers are in
[the baseline report](../reports/stage_00_baseline.md).

## What is built

```mermaid
flowchart TB
    PUB["Public data<br/>EPA, EIA, weather, site plans"] --> RAW[("Raw files<br/>with checksums")]
    RAW --> CMP["Compare EPA and EIA"]
    CMP --> RULES["Rules"] --> QUEUE[("Review queue")]
    CMP --> AGENT["AI agent"] --> QUEUE
    QUEUE --> PERSON(["Person decides"]) --> GOLD[("Golden record<br/>local file, the master today")]
    CMP -->|"no conflict"| GOLD
    GOLD -->|"one way"| SF["Salesforce practice org<br/>Account, Asset"]
    RAW --> READY["Label and check each hour"] --> HOURS[("Hourly table")]
    HOURS --> DB[("SQL database")]
    HOURS --> REP["Readiness report"]
```

**The main gap to the target:** the master is a local file, and Salesforce holds a copy. In the
target, Salesforce is the master and the local file is the copy.

| Part | Code | State |
|---|---|---|
| Download and checksums | `ingest.py`, `documents.py` | Works |
| Compare, rules, golden record | `conflicts.py`, `resolving.py`, `golden_record.py` | Works |
| AI research agent | `agent/` | Works; paid; 55 conflicts not studied |
| Review page and decision log | `review_page.py`, `decisions.py` | Works; the reviewer types a name, with no login |
| Salesforce load, and a read-only check | `integration/crm.py`, `integration/crm_check.py` | Works; adds new records only; two objects |
| Matching of made-up customers | `synthetic.py`, `matching.py` | Works on 43 records |
| Hourly checks, contract and report | `readiness.py`, `contracts.py`, `readiness_report.py` | Works for two units |
| SQL database | `warehouse.py`, `sql/` | Works for two units |
| ERP, project, calendar and finance systems | | Not built |
| Salesforce Flow, reports and dashboard | | Not built |
| Prediction, planning, project agents | | Not built |

## Known problems

| # | Problem | Effect today | Planned for |
|---|---|---|---|
| 1 | *Fixed on 25 December 2026.* A generator with a missing capacity or start year counted as "no conflict" | None: no value was missing in the current 206 | Done in stage 1 |
| 2 | The agent's cost limit is checked before each request, so the last one can go over it. Four cases run at once, so the total can too | Highest case so far cost $0.12, against a limit of $0.50 | Stage 3 |
| 3 | Anyone who opens the review page can approve under any name | Acceptable for one person on one computer | Stage 3 |
| 4 | EPA is one year (2023) and EIA is one year (2024), so some conflicts may be real changes | Not measured | Stage 1 |
| 5 | The AI test has 15 answers from one reviewer, and the rules were written after seeing the same cases | The scores cannot be generalized | Stage 3 |
| 6 | Usable hours are just under the target of 1,500 a year for both units | Stated in the readiness report | Stage 6 |
| 7 | Unit 2 read 2 to 3% below its normal heat rate from March to July 2022, around the meter fault | Could look like a real improvement | Stage 6 |
| 8 | No automatic test run on GitHub, no list of exact package versions, and `ruff` is not installed here | A new computer may behave differently | Stage 9 |
| 9 | The Salesforce connection runs as a System Administrator | The load could change anything in the org, not only its own records | Stage 2 |
| 10 | *Fixed on 25 December 2026.* The list of raw file checksums was rebuilt from the files each time | None: the 28 files still match | Done in stage 1 |
| 11 | 15 of Florida's 187 turbine units have no EIA partner, most of them built since 2018 | The golden record leaves out the newest large plants. They are now listed in `unmatched.parquet` | A reviewed link for each unit, stage 3 |
| 12 | *Fixed on 25 December 2026.* The load overwrote corrections made in Salesforce | None: no value differed when it was checked | Done in stage 2 |
