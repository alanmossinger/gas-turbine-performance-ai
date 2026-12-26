# Current state

What exists on 25 December 2026, at the end of stage 2. The first numbers are in
[the baseline report](../reports/stage_00_baseline.md), and the Salesforce checks are in
[the stage 2 report](../reports/stage_02_salesforce.md).

## What is built

```mermaid
flowchart TB
    PUB["Public data<br/>EPA, EIA, weather, site plans"] --> RAW[("Raw files<br/>with checksums")]
    RAW --> CMP["Compare EPA and EIA"]
    CMP --> RULES["Rules"] --> QUEUE[("Review queue")]
    CMP --> AGENT["AI agent"] --> QUEUE
    QUEUE --> PERSON(["Person decides"]) --> GOLD[("Golden record<br/>local file, prepares new records")]
    CMP -->|"no conflict"| GOLD
    GOLD -->|"new records only"| SF["Salesforce practice org: the master<br/>Account, Asset, Opportunity,<br/>Project, System Reference"]
    RAW --> READY["Label and check each hour"] --> HOURS[("Hourly table")]
    HOURS --> DB[("SQL database")]
    HOURS --> REP["Readiness report"]
```

**The main gap to the target:** no other system is connected to Salesforce yet, and a blocked installation
does not create a task. The approval of a change also still happens outside Salesforce.

| Part | Code | State |
|---|---|---|
| Download and checksums | `ingest.py`, `documents.py` | Works |
| Compare, rules, golden record | `conflicts.py`, `resolving.py`, `golden_record.py` | Works |
| AI research agent | `agent/` | Works; paid; 55 conflicts not studied |
| Review page and decision log | `review_page.py`, `decisions.py` | Works; the reviewer types a name, with no login |
| Salesforce load, and a read-only check | `integration/crm.py`, `integration/crm_check.py` | Works; adds new records only |
| Salesforce setup, ID links and live checks | `salesforce/`, `integration/setup_crm.py`, `integration/migrate.py`, `integration/live_checks.py` | Works; the script runs as a limited user since 25 December 2026 |
| Matching of made-up customers | `synthetic.py`, `matching.py` | Works on 43 records |
| Hourly checks, contract and report | `readiness.py`, `contracts.py`, `readiness_report.py` | Works for two units |
| SQL database | `warehouse.py`, `sql/` | Works for two units |
| Simulated ERP and its messages | `simulators/erp.py`, `integration/requirements_sync.py` | Connected to the practice org; first 3 messages applied |
| Project, calendar and finance systems | | Not built |
| Salesforce Flows for readiness and its task | `salesforce/flows/` | Switched on; the first late part blocked its project and created one task |
| Salesforce reports and dashboard | | Not built |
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
| 8 | *Fixed on 25 December 2026.* No automatic test run on GitHub and no list of exact package versions. A fresh copy also stopped at the third step, because a folder was missing | None: a fresh copy gives the same golden record | Done early |
| 9 | *Fixed on 25 December 2026.* The Salesforce connection ran as a System Administrator | None: it now runs as a user that cannot change or delete an asset | Done in stage 2 |
| 10 | *Fixed on 25 December 2026.* The list of raw file checksums was rebuilt from the files each time | None: the 28 files still match | Done in stage 1 |
| 11 | 15 of Florida's 187 turbine units have no EIA partner, most of them built since 2018 | The golden record leaves out the newest large plants. They are now listed in `unmatched.parquet` | A reviewed link for each unit, stage 3 |
| 12 | *Fixed on 25 December 2026.* The load overwrote corrections made in Salesforce | None: no value differed when it was checked | Done in stage 2 |
| 13 | *Fixed on 25 December 2026.* The Salesforce commands ended as a success even when a check, a load or a setup test had failed. Found in a review | Past results are not affected: they were read line by line and all passed | Done in stage 2 |
| 14 | The limited user cannot see two asset fields, the account and the description. Found when the script first ran as that user | The public-data load and `crm_check` stop for assets. No data is affected | The setup file is corrected; it still has to be saved in the org |
