# Implementation plan

The project shows how a gas turbine service business could run on trusted shared data, with
Salesforce as the master system and simulated ERP, project and calendar systems around it. It
uses public U.S. energy data and made-up business records. It is an independent portfolio
project.

**The business question:** which planned installations are ready, what blocks the others, and how
should limited crews and parts be used?

## Code and Salesforce, side by side

The project shows both on purpose. The Python agent and the notebooks stay a visible part of it, and
nothing already built is replaced by a Salesforce feature.

| Part | Done in code | Done in Salesforce |
|---|---|---|
| Finding and researching conflicts | Rules, and an AI agent with its own tools, limits and tests | Receives the proposed change |
| Approving a change | Review page and decision log | Roles and approval, from stage 3 |
| Shared records | Checks, matching and the load by external ID | The master, from stage 2 |
| A blocked installation | The simulated systems that send the late part | The Flow that creates the task, from stage 5 |
| Analysis and models | Notebooks, SQL and Python | Shows the result to the people who act on it |
| AI assistants | The Python agents, compared with simple rules | A native agent only if the org allows it |

**Why both:** Salesforce is where people work and where shared records live. Code does what a CRM is
not made for: reading public documents, checking evidence, handling years of hourly data and
measuring whether the AI is right.

## Stages

One stage at a time. Each ends with a report, a test run and a review before the next one starts.

| Stage | What it adds | Status |
|---|---|---|
| 0. Baseline | Every existing number recomputed from the files, with an evidence ledger | Done |
| 1. Data foundation | Missing values stop a record; monthly EIA-860M history of planned generators | Done |
| 2. Salesforce as the master | Enterprise IDs, projects and system references; approved changes start in Salesforce | [Working in the practice org](../reports/stage_02_salesforce.md) with a limited user for the script |
| 3. Master data stewardship | Proposed changes, roles and approvals in Salesforce; an independent AI test | Partly built, outside Salesforce |
| 4. Connected systems | Simulated ERP, project, calendar and finance systems, with retries and replay | Started: the simulated ERP is connected to the practice org |
| 5. Installation workflow | A native Salesforce Flow that turns a late part into one task, and a dashboard | Started: 10 of 11 cases of the late part passed live; the dashboard works |
| 6. Prediction | Changes in planned dates; heat rate models on real hourly data | Hourly data is ready for two units |
| 7. Planning | Simulated installation jobs; simple rules compared with an optimizer | Planned |
| 8. AI assistants | A project readiness agent beside the master data agent, with tests | Planned |
| 9. Packaging | One application, setup and recovery guides | Planned |
| 10. Results | Before and after, with limits | Planned |

Stages 0 to 5 make the smallest complete demonstration. They come before the later models.

## The first milestone: one late part, from start to finish

**Complete on 26 December 2026.** Case 7, a broken connection, is tested against a stand-in only.

One complete event before any stage is widened. All records in it are `SIMULATED`.
[The design](late_part_workflow.md) is approved. The simulated ERP and the integration are built and tested
against a stand-in. The object, rules and Flows are saved in the practice org, and all cases
except a broken connection passed there. The dashboard shows it too, and 20 repeats took 0.8 seconds in the middle.

1. The simulated ERP reports that a component arrives after the target date of a demo project.
2. The project's readiness in Salesforce changes from "Ready" to "Blocked".
3. A Salesforce Flow creates exactly one task for the project's owner. The same message sent twice creates no
   second task.
4. A dashboard shows the blocked project, the reason and the days of delay.
5. When the part arrives, the task is closed, and the project is ready once a person confirms it.

It takes a thin slice of stage 4 and stage 5, so it comes before stage 3. What is measured: messages sent,
tasks created, repeats ignored, and the time from message to task. These numbers show that the workflow works.
They do not show a business saving, because the projects are invented.

## Kinds of evidence

Every number in [the evidence ledger](../reports/evidence_ledger.csv) carries one label.

| Label | Meaning |
|---|---|
| `PUBLIC-OBSERVED` | Public data, or a result computed from it |
| `LIVE-PRACTICE-ORG` | Really done in a free Salesforce practice org |
| `SIMULATED` | Invented records. Never linked to a real operator |
| `MOCK-TESTED` | Tested against a stand-in, not the real system |
| `PLANNED` | Not built |

## Rules

- No Salesforce write, paid AI call or push without approval for that step.
- Preview before every write, and read the records back after it.
- Public operators are never described as customers.
- A failed test or a negative result is reported like any other.
