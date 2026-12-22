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

## Reference architecture: master data in the CRM

**Status: a design, not something this project has built.** It shows how a gas turbine
service business could use its CRM as the master for customers and turbines. The system
names are generic, and any real company would need to check it against what it already has.

```mermaid
flowchart TB
    SRC["<b>Source systems</b><br/>ERP and finance<br/>Project management<br/>Installed base<br/>Event calendar<br/>Plant data"]
    INT["<b>Integration layer</b><br/>APIs, events, orchestration"]
    OWN(["Data owners<br/>and stewards"])
    MDM["<b>Master data rules</b><br/>match, validate,<br/>assign ID, approve"]
    CRM["<b>CRM: the master</b><br/>Customer, site, turbine<br/>Opportunity and case<br/>References to contract,<br/>project and finance"]
    LAKE[("<b>Analytical platform</b><br/>history and transactions")]
    USE["Dashboards<br/>Predictive models<br/>AI agents"]

    SRC <-->|"updates in,<br/>approved records out"| INT
    INT -->|"incoming records"| MDM
    OWN -->|"decide conflicts"| MDM
    MDM <-->|"check and approve"| CRM
    CRM ==>|"approved changes"| INT
    INT -->|"history and<br/>transactions"| LAKE
    CRM -->|"master records"| LAKE
    LAKE --> USE
    USE -.->|"recommendation,<br/>approved by a person"| CRM
```

### How to read it

1. **One place to create and correct.** Customers and turbines are created and corrected in
   the CRM. The other systems receive the approved record and store its CRM ID.
2. **Every record is checked.** The rules apply to records arriving from other systems and
   to records typed into the CRM.
3. **One way out.** Approved changes leave the CRM through the integration layer. No system
   is updated directly.
4. **History does not pass through the CRM.** Costs, project history and plant data go
   straight from the integration layer to the analytical platform.
5. **AI recommends, a person approves.** A model or agent can propose a case. It cannot
   change a master record by itself.

### Who is the master for what

| Data | Created and corrected in | Other systems |
|---|---|---|
| Customer, site, turbine identity | CRM | Receive it and store the CRM ID |
| Opportunity, case | CRM | Refer to it by ID |
| Costs, orders, invoices | ERP | CRM holds a reference only |
| Project progress, outage dates | Project management | CRM holds a reference only |
| Operating data and history | Plant systems | Analytical platform stores it, linked by turbine ID |

The master data rules can run inside the CRM or in a separate master data tool. That choice
depends on what the company already owns.

### What this project covers

| Part of the design | In this repo |
|---|---|
| Matching records from several sources | `src/gtperf/master_data.py` joins EPA and EIA records for the same turbine |
| History and transactions | The raw, interim and processed zones (Level 2) |
| CRM, ERP and write-back | Planned: a free CRM developer org and a local mock ERP table |

The registry in this repo uses the **consolidation** style: it combines the sources for
analysis and sends nothing back. The design above goes further, because approved records are
sent back to the source systems.


# Decision record 0001

Why decision records exist: a diagram shows what the system looks like. A decision record shows why, and which alternatives were turned down. A year from now, nobody remembers why the code lives in src/; the record does. In an interview, "here are the decisions I recorded and the options I rejected" shows judgment, not just output.

The usual format is an ADR (architecture decision record): a short file with a number, written once and never rewritten. If the decision changes, you write a new record that replaces it.


## Change log
- 2026-12-17: Level 1 context and Level 2 containers drafted. See decision 0001.
- 2026-12-19: Screening step and reports store added; manifest shown as part of the raw zone. Schema check, retries and skip-if-present stay inside the ingest job (component level). See decision 0003.
- 2026-12-21: Reference architecture for master data in a CRM added. Design only; the CRM and ERP parts are planned, not built.
