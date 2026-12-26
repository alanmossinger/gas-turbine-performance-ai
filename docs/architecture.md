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
    RAW --> CLEAN[Label and check job] --> GATE{Data contract} --> INT[(interim zone)]
    INT --> READY[Readiness report] --> REP
    INT --> FEAT[Feature job] --> PROC[(processed zone)]
    RAW --> PLAN[Planned turbine history] --> INT
    INT --> START[Start date report] --> REP
    INT --> WH[Warehouse build] --> DB[(SQL database)]
    PROC --> TRAIN[Training job] --> REG[(Model store)]
    REG --> API[Prediction API] --> AG[AI agent]
```

## Level 3: Components of the master data agent (Stage 3B)

How a conflict between EPA and EIA becomes an approved value. Blue is ordinary code, orange
is the AI, green is a person. Counts are from 24 December 2026.

```mermaid
flowchart TB
    SRC["EPA and EIA records<br/>206 Florida generators"]
    CMP["<b>Compare</b><br/>capacity and start year"]
    RULES["<b>Rules</b><br/>89 fields in conflict"]
    AGENT["<b>Agent</b><br/>investigates and proposes"]
    TOOLS["<b>Read-only tools</b><br/>EPA and EIA values<br/>7 owner site plans"]
    QUEUE[("<b>Review queue</b><br/>answer, reason, evidence")]
    PERSON(["<b>Person</b><br/>approves, rejects<br/>or corrects"])
    LOG[("<b>Decision log</b><br/>who, when, why")]
    GOLD[("<b>Golden record</b><br/>one row per generator")]
    CRM["<b>CRM</b><br/>operators and generators"]

    SRC --> CMP
    CMP -->|"122 generators agree"| GOLD
    CMP -->|"84 generators disagree"| RULES
    RULES -->|"known pattern:<br/>16 fields"| QUEUE
    RULES -->|"no pattern:<br/>73 fields"| AGENT
    AGENT <-->|"every call logged"| TOOLS
    AGENT -->|"numbers and quotes<br/>checked by code"| QUEUE
    QUEUE --> PERSON
    PERSON --> LOG
    LOG -->|"approved or corrected"| GOLD
    GOLD -.->|"no open conflict,<br/>matched on external ID"| CRM

    classDef code fill:#dbeafe,stroke:#1d4ed8,color:#111827
    classDef ai fill:#ffedd5,stroke:#c2410c,color:#111827
    classDef person fill:#dcfce7,stroke:#15803d,color:#111827
    classDef store fill:#f3f4f6,stroke:#4b5563,color:#111827
    class CMP,RULES,TOOLS code
    class AGENT ai
    class PERSON person
    class SRC,QUEUE,LOG,GOLD,CRM store
```

1. **Rules go first.** They are free and always give the same answer.
2. **The agent only proposes.** It has no tool that approves an answer or changes a record.
3. **One gate.** Answers from rules and agent wait in the same queue for the same person.
4. **Only settled records leave.** Until a person settles every answer, a disputed generator
   keeps its EIA value in the golden record, marked "in conflict", and is not sent to the CRM.

"Agree" means the capacities are within 5% and the start years less than 2 years apart.

The dotted line has run against a free Salesforce practice org. The first load created 15
operators and 122 generators. A second one created none. Since 25 December 2026, a load never changes a
record that is already there. The 84 disputed generators were not sent. After a person made 19 decisions, 13 of those
generators had no open conflict left, and the next loads added them. Decision 0004 explains who decides what.

| Box | Code |
|---|---|
| Compare, rules | `conflicts.py`, `resolving.py`, `rule_proposals.py` |
| Agent, tools, queue | `agent/reconcile.py`, `agent/conflict_tools.py`, `agent/review_queue.py` |
| Review page, decision log | `review_page.py`, `decisions.py` |
| Golden record, CRM load | `golden_record.py`, `integration/crm.py` |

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
| Master data rules and data owner | Level 3 above: rules, a review queue and a person who approves |
| CRM | `src/gtperf/integration/crm.py` loads a free Salesforce practice org. See `crm_setup.md` |
| ID cross-reference table | The System Reference object in Salesforce, with 177 links. See `salesforce_master.md` |
| ERP and write-back | `src/gtperf/simulators/erp.py`, a simulated ERP. Its dates reach Salesforce through the integration. Nothing is written back to it |

The registry in this repo uses the **consolidation** style: it combines the sources for
analysis and sends nothing back to EPA or EIA. New golden records are added to
Salesforce, which is the master from then on. The design above goes further, because approved records are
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
- 2026-12-24: Level 3 added for the master data agent: rules, agent, review queue, person, golden record and CRM load. See decision 0004.
- 2026-12-24: CRM load run twice against a free Salesforce practice org: 137 records created, then updated, no duplicates.
- 2026-12-25: SQL database added to Level 2, built from the interim zone. See `data_model.md` and decision 0005.
- 2026-12-25: Data contract and readiness report added to Level 2. The project now follows `implementation_plan.md`, where Salesforce becomes the master. `current_state.md` shows what is built today.
- 2026-12-25: Planned turbine history (72 monthly EIA files) and its start date report added to Level 2.
- 2026-12-25: The Salesforce load now adds records and never changes one. The design for Salesforce as the master is in `salesforce_master.md`. See decision 0006.
- 2026-12-25: The new Salesforce objects, fields and rules are in the practice org. The 151 records are marked as public data and have 177 references to their EIA and EPA IDs.
- 2026-12-25: One invented customer chain added. All 10 rules and the protection of a correction were tried in the live org. GitHub now runs the tests with exact package versions.
- 2026-12-25: Design approved for the first connected workflow, from a late part to a task. See `late_part_workflow.md` and decision 0007.
- 2026-12-25: Simulated ERP with an outbox, and the integration that reads it, built and tested against a stand-in.
- 2026-12-25: Project Requirement object, two rules and two Flows written as files and tested in the org without saving.
- 2026-12-25: Every Salesforce command now ends with an error when something failed, so a scheduler or GitHub can notice.
- 2026-12-25: Project Requirement and both Flows saved in the practice org. No ERP message has been sent yet.
- 2026-12-25: The script runs as its own Salesforce user with limited rights. A change and a deletion of an asset were refused.
- 2026-12-25: First late part, from the simulated ERP to Salesforce: the project turned Blocked, with one task for its owner.
- 2026-12-26: 10 of 11 cases of the late part passed in the practice org. Case 7, a broken connection, is tested against a stand-in only.
- 2026-12-26: Dashboard, 3 reports and 5 more demo projects saved in the practice org.
- 2026-12-26: First milestone complete: one late part, from the simulated ERP to a task and a dashboard, in about 1 second.
