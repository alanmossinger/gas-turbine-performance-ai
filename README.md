# Gas Turbine Performance AI

Public data on U.S. gas turbines, turned into records and answers a service team can trust.

The project asks what a turbine operator or manufacturer asks: is this unit burning as
little fuel as it should, did the last outage improve it, and how does the answer reach the
people who act on it? It is being built in stages. **The first finished piece is the master
data agent below. The performance models come next.**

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

## Project status

| Part | Status |
|---|---|
| Data gathering: EPA, EIA and weather, with checks and a manifest | Done for one plant with two sister units, 2019 to 2024 |
| SQL database of hourly operation, with five example queries | Done for the same plant |
| Master data agent, review page and CRM load | Working; 55 conflicts not researched yet |
| Heat rate and output models, and a test of whether an outage improved a unit | Planned |
| Agent that answers performance questions | Planned |
| Port to Databricks | Planned |

## Limits

- **Public data only.** There are no sensors from inside the turbine, and load is measured
  before the plant's own use.
- **The CRM is a free Salesforce practice org,** not a company system. The load goes one way:
  nothing is sent back to the sources.
- **The test is small.** It has 15 answers. The labels were drafted with an AI model and
  checked by one reviewer, and the rules were written after studying these same Florida cases.
- **One person reviewed everything.** 28 of the 34 decisions were approved in two groups, not
  one by one.
- **The customer, ERP and project records are made up,** with errors planted on purpose. They
  are never linked to a real operator.

## Run it

You need Python 3.11 or later. The tests need no keys and no downloads.

```
git clone https://github.com/alanmossinger/gas-turbine-performance-ai.git
cd gas-turbine-performance-ai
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
| 7. Preview the CRM load; add `load` to send it | `python -m gtperf.integration.crm` |
| 8. Build the unit registry | `python -m gtperf.master_data` |
| 9. Check and label every hour of operation | `python -m gtperf.readiness` |
| 10. Build the SQL database and run its queries | `python -m gtperf.warehouse` |

Step 7 needs a free Salesforce org. [The setup guide](docs/crm_setup.md) explains how. The
decision log is not in the repo, so a fresh copy starts with every conflict open.

## Where to look

- [Architecture](docs/architecture.md): diagrams from the whole system down to the agent.
- [Decision records](docs/decisions): what was chosen, what was not, and why.
- [Data gathering notebook](notebooks/01_data_gathering.ipynb): the sources and first findings.
- [Unit screening](reports/unit_screening.md): how the turbines were chosen.
- [SQL](sql): the database tables and five example queries.
- [Data model](docs/data_model.md): the table diagram and how changes over time are handled.
- [Data dictionary](docs/data_dictionary.md): every column, its unit and its source.
- [Glossary](docs/glossary.md): the terms in plain language.

## Sources

EPA Clean Air Markets data, the EPA-EIA Power Sector Data Crosswalk, EIA Form 860, and Florida
utilities' ten-year site plans. Weather data by [Open-Meteo.com](https://open-meteo.com/),
licensed CC BY 4.0.
