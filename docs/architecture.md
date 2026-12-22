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
    SRC["<b>Source systems</b><br/>ERP and finance<br/>Project management<br/>Installed base<br/>Event calendar<br/>Plant data<br/><i>each has its own ID</i>"]
    INT["<b>Integration layer</b><br/>APIs, events, orchestration"]
    OWN(["Data owners<br/>and stewards"])
    MDM["<b>Master data rules</b><br/>find by ID, match, validate<br/><b>ID cross-reference table</b>"]
    CRM["<b>CRM: the master</b><br/><b>one enterprise ID</b> for each<br/>customer, site, turbine,<br/>opportunity, project<br/>Cases<br/>References to contract,<br/>progress and finance"]
    LAKE[("<b>Analytical platform</b><br/>history and transactions")]
    USE["Dashboards<br/>Predictive models<br/>AI agents"]

    SRC <-->|"each system uses<br/>its own ID"| INT
    INT -->|"record + own ID"| MDM
    OWN -->|"decide conflicts"| MDM
    MDM <-->|"check and approve"| CRM
    CRM ==>|"approved record<br/>+ enterprise ID"| INT
    INT -->|"history and transactions<br/>+ system's own ID"| LAKE
    CRM -->|"master records<br/>+ ID table"| LAKE
    LAKE --> USE
    USE -.->|"recommendation,<br/>approved by a person"| CRM
```

### How to read it

1. **One place to create and correct.** Customers and turbines are created and corrected in
   the CRM. The other systems receive the approved record under their own ID.
2. **Every record is checked.** The rules apply to records arriving from other systems and
   to records typed into the CRM.
3. **One way out.** Approved changes leave the CRM through the integration layer. No system
   is updated directly.
4. **History does not pass through the CRM.** Costs, project history and plant data go
   straight from the integration layer to the analytical platform.
5. **AI recommends, a person approves.** A model or agent can propose a case. It cannot
   change a master record by itself.

### Where the IDs live: the cross-reference table

Every system keeps its own ID. One **enterprise ID** links them, and a cross-reference table
(also called an identity crosswalk) holds one row per system ID. The EPA and EIA rows are
real, from this project's registry. All other values are invented.

| Enterprise ID | Entity type | Source system | Source record ID | Status | Matched by |
|---|---|---|---|---|---|
| CUST-001 | Customer | CRM | CRM-10001 | active | created here |
| CUST-001 | Customer | ERP | ERP-5421 | active | manual review |
| SITE-001 | Site | CRM | CRM-20001 | active | created here |
| SITE-001 | Site | EPA | 56799 | active | exact ID |
| AST-001 | Asset | CRM | CRM-80001 | active | created here |
| AST-001 | Asset | ERP | EQ-87421 | active | serial number |
| AST-001 | Asset | EPA | 56799 / 1 | active | exact ID |
| AST-001 | Asset | EIA | 56799 / 1 | active | exact ID |
| OPP-001 | Opportunity | CRM | CRM-30001 | active | created here |
| PRJ-001 | Project | Project management | PM-90001 | active | created here |
| PRJ-001 | Project | ERP | WBS-45021 | active | exact ID |

The full table also stores who approved each match, and the dates it is valid from and to.

Rules for the table:

1. **One meaning per source ID.** The combination of source system, entity type and source
   record ID appears only once among active rows. Several source IDs may point to the same
   enterprise ID, for example when the ERP holds the same turbine twice.
2. **The enterprise ID never changes, is never reused, and carries no meaning.** Name, unit
   number and serial number are fields, because they can change or repeat.
3. **Nothing is deleted.** When two records are merged, the old row is marked retired.
4. **The table says what is the same, not what belongs together.** That `AST-001` belongs to
   `SITE-001` and `CUST-001` is stored on the asset record in the CRM.

`AST-001` names the turbine position. The serial number names the machine installed in it,
which can be swapped.

How the integration uses it:

1. **In:** a source sends a record with its own ID, and the table is searched for that ID.
2. **Found:** the existing record is updated. **Not found:** the rules look for a match on
   site, unit and serial number. A new enterprise ID is created only when nothing matches.
3. **Out:** the table gives each target system's own ID, so the approved change reaches the
   right record there.
4. **Analysis:** costs, projects and plant data arrive with their own system's ID. The
   analytical platform uses the table to add the enterprise ID, then joins on it.

The table belongs to the master data layer. The integration layer reads it but is not the
only place it is kept.

### Who is the master for what

| Data | Created and corrected in | Other systems |
|---|---|---|
| Customer, site, turbine identity | CRM | Receive it under their own ID |
| Opportunity, case | CRM | Refer to it by ID |
| Costs, orders, invoices | ERP | CRM holds a reference only |
| Project progress, outage dates | Project management | CRM holds a reference only |
| Operating data and history | Plant systems | Analytical platform stores it, linked by enterprise ID |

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
- 2026-12-21: IDs added to the reference architecture: one enterprise ID per customer, site, turbine and project, with a cross-reference table to each system's own ID.
- 2026-12-22: Opportunity (`OPP-001`) added to the cross-reference table, and opportunity and project added to the CRM box in the diagram.
