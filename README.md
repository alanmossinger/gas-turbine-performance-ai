# Gas Turbine Salesforce AI Workflows

**Master data, enterprise integration and decision support for a gas turbine service business.**

The project asks: which planned installations are ready, what blocks the others, and can the
people who decide trust the data? It uses public U.S. energy data and a free Salesforce practice
org. It is being built in stages. **The first finished piece is the master data agent below.**
[The implementation plan](docs/implementation_plan.md) shows what comes next. This is an
independent portfolio project, built with AI help.

## Master data agent

**The problem.** Two U.S. agencies, EPA and EIA, describe the same generators and often
disagree. In Florida, 84 of 206 generators have a different capacity or start year. If the
wrong value is loaded into a CRM, the quotes and service plans built on it can be wrong too.

**The approach.** Simple rules answer the known patterns. An AI agent researches the rest in
public documents. A person decides. Only settled records reach the CRM.

```mermaid
flowchart TB
    SRC["EPA and EIA<br/>206 generators"] --> CMP["Compare"]
    CMP -->|"89 conflicts"| RULES["Rules"]
    RULES -->|"16 known patterns"| QUEUE[("Review queue")]
    RULES -->|"73 left open"| AGENT["AI agent<br/>18 researched so far"]
    AGENT -->|"answer + evidence"| QUEUE
    QUEUE --> PERSON(["Person decides"])
    PERSON --> GOLD[("Golden record")]
    CMP -->|"122 agree"| GOLD
    GOLD -->|"135 settled"| CRM["Salesforce<br/>practice org"]
```

**The result so far.**

![Bar chart: 18 of 89 conflicts are settled, 16 need more evidence, and 55 have no answer yet](reports/figures/stage3b_conflict_results.png)

| Check | Result |
|---|---|
| Records in Salesforce | 135 generators and 16 operators; every field matched the golden record when read back |
| Loading twice | The second load updated the same records and created no duplicates |
| Generators held back | 71, because at least one value is still open |
| Test on 15 reviewed answers, rules alone | 13 right, 0 wrong, 2 missed |
| Same test, rules and agent | 13 right, 1 wrong, 1 missed |
| Customer matching, on made-up records | All 39 true matches found among 43 records, no false merge |
| Cost of the agent | About $0.08 per generator |

**What I learned.** The agent did not beat the rules on accuracy. Its value is the research:
it finds the page, quotes it, and says when the evidence is not enough. In the test it gave
one wrong answer with a convincing reason. That is why a person decides.

### How to use AI on master data without losing control

Let AI do the research, and keep the decision with a person. In practice that means five
things:

| Principle | Why it matters | In this project |
|---|---|---|
| Use simple rules first | They are free, give the same answer every time, and are easy to check | Rules answered 16 of the 89 conflicts |
| Let the AI propose, never change | A wrong answer can then be stopped before it spreads | The agent has no tool to approve an answer or change a record |
| Check its evidence with code | AI can sound sure and still be wrong | Code redoes every calculation and checks that every quote is on the page |
| Let a person decide, and log it | Someone is responsible, and the reason can be found later | Each decision has a name, a time and a reason; a correction is kept next to the agent's answer |
| Accept "cannot decide" | An open question is safer than a wrong value | 16 conflicts stay undecided, and those generators are not sent to the CRM |

**An example.** At one Florida plant, EPA says a steam turbine started in 1999 and EIA says 2002.
The agent found the right page in the owner's site plan: the gas turbine was finished in 1999,
and the steam turbine was added in 2002. But it concluded that EPA was wrong. The reviewer
corrected it: both years are right, because they describe different machines. The log keeps
the agent's answer, the correction and the reason.

Each case also has a step limit and a cost limit, and every tool call is logged.

The reasons behind this design are in
[decision record 0004](docs/decisions/0004-rules-agent-and-person.md).

## Do planned gas turbines start on time?

Mostly not. In 72 monthly EIA lists, **17% of planned U.S. gas turbines were running by the first
planned month, and 62% a year later.** Turbines already under construction catch up; many of the
others are canceled. EIA does not say why a date moved.
[Full report and limits](reports/planned_projects.md).

![Share of turbines running after the first planned date](reports/figures/stage1_planned_start_dates.png)

## Project status

| Part | Status |
|---|---|
| Data gathering: EPA, EIA and weather, with checks and a manifest | Done for one plant with two sister units, 2019 to 2024 |
| SQL database of hourly operation, with five example queries | Done for the same plant |
| Master data agent, review page and CRM load | Working; 55 conflicts not researched yet |
| Data contract and readiness report for the hourly data | Done for the same plant |
| Planned gas turbines in the U.S.: do they start on time? | Done, from 72 monthly EIA files |
| Baseline: every number recomputed from the files | Done, with Salesforce read back |
| Salesforce as the master system, with projects and enterprise IDs | Planned |
| Simulated ERP, project, calendar and finance systems | Planned |
| Salesforce Flow and dashboard for blocked installations | Planned |
| Prediction, planning and project agents | Planned |

## Limits

- **Public data only.** There are no sensors from inside the turbine, and load is measured
  before the plant's own use.
- **The 206 generators are not all of Florida's.** 15 of 187 turbine units have no link between
  EPA and EIA, and most of them were built since 2018. They are listed, not guessed.
- **The CRM is a free Salesforce practice org,** not a company system. The load only
  adds new records, and nothing is sent back to the sources.
- **The test is small.** It has 15 answers. The labels were drafted with an AI model and
  checked by one reviewer, and the rules were written after studying these same Florida cases.
- **One person reviewed everything.** 28 of the 34 decisions were approved in two groups, not
  one by one.
- **The customer, ERP and project records are made up,** with errors planted on purpose. They
  are never linked to a real operator.

## Run it

You need Python 3.11 or later. The tests need no keys and no downloads.

```
git clone https://github.com/alanmossinger/gas-turbine-salesforce-ai-workflows.git
cd gas-turbine-salesforce-ai-workflows
python -m venv .venv
.venv\Scripts\activate          # macOS or Linux: source .venv/bin/activate
pip install -e ".[dev]"
pytest
```

To rebuild the results, copy `.env.example` to `.env` and add a free
[EPA API key](https://www.epa.gov/power-sector/cam-api-portal). Then run these in order:

| Step | Command |
|---|---|
| 1. Download the public data | `python -m gtperf.ingest` |
| 2. Download the owners' site plans | `python -m gtperf.documents` |
| 3. Find the conflicts | `python -m gtperf.conflicts` |
| 4. Send the rules' answers to the review queue | `python -m gtperf.rule_proposals` |
| 5. Research one case with the agent (paid, needs a Claude API key) | `python -m gtperf.agent.reconcile 7873-3` |
| 6. Review the answers | `streamlit run src/gtperf/review_page.py` |
| 7. Preview the new records for Salesforce; add `load` to send them | `python -m gtperf.integration.crm` |
| 8. Build the unit registry | `python -m gtperf.master_data` |
| 9. Check and label every hour of operation | `python -m gtperf.readiness` |
| 10. Write the readiness report | `python -m gtperf.readiness_report` |
| 11. Build the SQL database and run its queries | `python -m gtperf.warehouse` |
| 12. Compare Salesforce with the golden record, read only | `python -m gtperf.integration.crm_check` |
| 13. Download 72 monthly EIA files (742 MB) | `python -m gtperf.eia860m` |
| 14. Read them into one table | `python -m gtperf.planned` |
| 15. Follow every planned gas turbine | `python -m gtperf.schedule` |
| 16. Write the report on planned start dates | `python -m gtperf.schedule_report` |
| 17. Recompute the headline numbers | `python -m gtperf.baseline` |

Steps 7 and 12 need a free Salesforce org. [The setup guide](docs/crm_setup.md) explains how. The
decision log is not in the repo, so a fresh copy starts with every conflict open.

## Where to look

- [Implementation plan](docs/implementation_plan.md) and [current state](docs/current_state.md): what is
  built, what is not, and the known problems.
- [Baseline](reports/stage_00_baseline.md) and [evidence ledger](reports/evidence_ledger.csv): every number and its source.
- [Data foundation](reports/stage_01_data.md): how incomplete records are held back, and what is missing.
- [Planned gas turbines](reports/planned_projects.md): how often they start on the first planned date.
- [Salesforce as the master](docs/salesforce_master.md): the design, who owns each field, and the steps.
- [Architecture](docs/architecture.md): diagrams from the whole system down to the agent.
- [Decision records](docs/decisions): what was chosen, what was not, and why.
- [Data gathering notebook](notebooks/01_data_gathering.ipynb): the sources and first findings.
- [Data readiness](reports/readiness.md): is the hourly data good enough to model?
- [Unit screening](reports/unit_screening.md): how the turbines were chosen.
- [SQL](sql): the database tables and five example queries.
- [Data model](docs/data_model.md): the table diagram and how changes over time are handled.
- [Data dictionary](docs/data_dictionary.md): every column, its unit and its source.
- [Glossary](docs/glossary.md): the terms in plain language.

## Sources

EPA Clean Air Markets data, the EPA-EIA Power Sector Data Crosswalk, EIA Forms 860 and 860M, and Florida
utilities' ten-year site plans. Weather data by [Open-Meteo.com](https://open-meteo.com/),
licensed CC BY 4.0.
