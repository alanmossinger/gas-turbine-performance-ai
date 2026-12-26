# One late part, from the ERP to a task and a dashboard

**Status: approved on 25 December 2026. Step 1 is built: the simulated ERP and the integration, tested against a
stand-in (`MOCK-TESTED`). Steps 2 and 4 are done: the object, the rules and both
Flows are saved in the practice org and switched on. The first late part ran on 25 December 2026: the project
turned Blocked, 20 days late, with one task for its owner. Cases 2 to 6 and 8 to 10 passed too. Case 11 and the dashboard are open.** Every order, project and date is `SIMULATED`.

## The problem

A part will arrive after the date promised to the customer. The ERP knows it, but the project manager may not
see it until someone asks. The installation is then blocked, and nobody has been told to act.

**The goal:** the project shows that it is blocked, one person gets one task, and a manager sees it on a
dashboard, without anyone copying dates between systems.

## The story

| Step | What happens | Where |
|---|---|---|
| 1 | Project `DEMO-Example Unit 1 installation` is ready. Its target date is 1 June 2027 | Salesforce |
| 2 | The supplier moves a part from 10 May to 21 June 2027 | Simulated ERP |
| 3 | The ERP sends one message with its own order and project numbers | Integration |
| 4 | The project turns from Ready to **Blocked**, 20 days late | Salesforce |
| 5 | One task goes to the project's owner | Salesforce |
| 6 | The dashboard shows the project, the part and the days late | Salesforce |
| 7 | The part arrives. The task closes, and a person confirms that the project is ready | Both |

```mermaid
sequenceDiagram
    participant ERP as Simulated ERP
    participant INT as Integration (Python)
    participant SF as Salesforce
    participant PM as Project owner
    ERP->>INT: Part of order PO-1001 now arrives 21 June, version 2
    INT->>INT: Check the message, find the project by its ERP number
    INT->>SF: Update the requirement
    SF->>SF: Latest arrival is after the target date
    SF->>SF: Flow sets readiness to Blocked
    SF->>PM: Flow creates one task
    ERP->>INT: The same message again
    INT-->>ERP: Already applied, nothing sent
```

## The main choice: systems report facts, Salesforce decides

The ERP never says "blocked". It says "this part arrives on 21 June". Salesforce compares that with the target
date and decides. So the rule exists once, and it also works when a person moves the target date.
[Decision 0007](decisions/0007-systems-report-facts-salesforce-decides.md) has the options that were rejected.

```mermaid
flowchart LR
    ERP["Simulated ERP<br/>orders and parts"] --> OUT[("Outbox<br/>messages in order")]
    OUT --> W["Integration<br/>check, map, send, log"]
    W -->|"cannot be used"| Q[("Set aside<br/>for a person")]
    W -->|"date and status only"| REQ["Project Requirement"]
    subgraph SF["Salesforce"]
        REQ -->|"latest arrival"| PRJ["Installation Project"]
        PRJ --> F1["Flow 1<br/>set readiness"]
        F1 --> F2["Flow 2<br/>open or close the task"]
        F2 --> T["Task"]
        PRJ --> D["Report and dashboard"]
    end
```

## What is new in Salesforce

**One new object, Project Requirement:** one thing a project needs before it can start. First parts, later
crews and site work in the same table.

| Field | Example | Who writes it |
|---|---|---|
| Project | `PRJ-000001` | Integration, once |
| Requirement key, unique | `DEMO ERP\|PO-1001-10` | Integration, once |
| Type and description | Part, "Combustion liner set" | Integration |
| Expected date | 21 June 2027 | Integration |
| Status | Open, Met or Canceled | Integration |
| Source version | 2 | Integration. Salesforce refuses a lower number |

**New on Installation Project:**

| Field | How it is filled |
|---|---|
| Latest arrival | The latest expected date of its open requirements, calculated by Salesforce |
| Days late | Latest arrival minus target date |
| Confirmed ready | A person ticks it. The Flow clears it when a requirement becomes late |

**Two settings, switched on on 25 December 2026.** Before, a project could have no tasks and did not appear in
reports. Both are settings of the object. Both can be switched off again.
Tasks that exist then stay, but reports that combine them with projects are deleted
([Salesforce Help](https://help.salesforce.com/s/articleView?language=en_US&id=platform.tracking_activities_for_custom_objects.htm&type=5)).

## The readiness rule

The first line that fits decides.

| Situation | Readiness |
|---|---|
| Latest arrival is after the target date | **Blocked** |
| Latest arrival is in the last 14 days before the target date | **At risk** |
| Everything arrives in time, or is there, and a person confirmed it | **Ready** |
| Anything else | **Not assessed** |

The 14 days are an assumption, kept in one place so that they can be changed.

## The two Flows

| Flow | Starts when | Does |
|---|---|---|
| 1. Set readiness | A project is saved, also when a requirement changes its latest arrival | Applies the rule above |
| 2. Route the task | The readiness has changed | **To Blocked or At risk:** creates one task for the project's owner, if none is open. **Otherwise:** closes the open task |

**Why there is only one task.** The Flow first looks for an open readiness task on the project. A second late part
does not create another one; the project shows the worst date.

**If a Flow fails,** Salesforce undoes the whole change and returns an error. The message stays in the queue, so
no project is updated without its task.

## What the integration does with each message

| Message | Result |
|---|---|
| New and correct | Sent. Salesforce adds or updates the requirement by its key |
| Already applied | Ignored |
| Older than what Salesforce has | Set aside. Salesforce would refuse it too |
| Unknown project number, missing field or impossible date | Set aside, with the reason |
| Salesforce does not answer, or is busy | Tried 3 times with longer waits. Then this message and all after it wait for the next run, in order |
| The answer is lost, but the change was saved | The next try reads Salesforce first and does not write twice |

If the access or the setup is wrong, the integration stops and no message is lost.

The project is found through the System Reference table: `DEMO ERP|Project|P-1001` means `PRJ-000001`. The order
itself, its price and its supplier stay in the ERP.

The link is added once, by a person who knows both numbers. The command accepts demo projects only:

```
python -m gtperf.integration.requirements_sync link P-1001 PRJ-000001
```

### Try it without Salesforce

```
python -m gtperf.simulators.erp start
python -m gtperf.simulators.erp move PO-1001 10 2027-06-21
python -m gtperf.integration.requirements_sync        # checks the messages, sends none
```

The simulated ERP keeps its own small SQLite database, because it plays another company's system. An order line
and its message are saved together or not at all.

## Access

The integration user may read projects, and add or change **requirements only**. It cannot set the readiness,
the target date or a task. **This user must exist before the first message is sent**, because an administrator's
connection would not prove it.

## How it is proven

All cases run in the live practice org, except number 7, which needs a broken connection.

| # | Case | Expected |
|---|---|---|
| 1 | Part moves to 21 June | Blocked, 20 days late, 1 task for the owner |
| 2 | Same message again | No change, still 1 task |
| 3 | Older message arrives late | Set aside, no change |
| 4 | A second part is late too | Still 1 open task, the worst date is shown |
| 5 | Unknown project number | Set aside, no new record |
| 6 | The integration user tries to set the readiness | Refused by Salesforce |
| 7 | Salesforce does not answer twice | Applied on the third try, once. `MOCK-TESTED` |
| 8 | All parts arrive | Task closed, "Not assessed" until a person confirms, then Ready |
| 9 | A part is late again | Blocked again, 1 new task |
| 10 | A person moves the target date to 1 August | No longer blocked, task closed, with no ERP message |
| 11 | All messages are sent again | 0 changes, 0 tasks |

### Results so far

Run in the practice org on 25 December 2026, by the limited user (`LIVE-PRACTICE-ORG`, `SIMULATED` orders).

| What happened | Result |
|---|---|
| Two parts on time, 10 May 2027 | 2 requirements added. Readiness stayed "Not assessed", because nobody has confirmed it |
| Case 1: one part moved to 21 June 2027 | **Passed.** Readiness changed to Blocked, latest arrival 21 June, 20 days late, one open task for the owner. The limited user may not read tasks, so Alan checked this on the project's page |
| Case 2: the newest messages again, without the log | **Passed.** Salesforce was asked and nothing was written. `replay` also sent nothing |
| Case 3: an older message arrives late | **Passed.** Set aside, nothing changed |
| Case 4: the second part moved to 5 July 2027 | **Passed.** Latest arrival 5 July, 34 days late, still one open task. Alan checked this on the project's page |
| Case 5: an unknown project number | **Passed.** Set aside, nothing added |
| Case 6: the limited user sets the readiness | **Passed.** Refused by Salesforce |
| Case 8: both parts arrive, one after the other | **Passed.** After the first, the project stayed Blocked. After the second, it changed to "Not assessed". Alan saw on the project's page that the latest arrival is empty, the days late are 0 and the task is closed. Then he ticked Confirmed Ready, and Salesforce changed the project to Ready |
| Case 9: a part is late again | **Passed.** Readiness changed from Ready to Blocked, 20 days late. Alan saw on the project's page that Confirmed Ready is empty again, one new task is open, and the first task is still closed |
| Case 10: a person moves the target date to 1 August 2027 | **Passed.** Readiness changed from Blocked to "Not assessed". Alan saw on the project's page that the days late are 0 and no task is open. The ERP sent no message: it still has 7 |
| Public records | 0 accounts, assets and opportunities changed |

Cases 2, 3, 5 and 6 can be run again at any time with `python -m gtperf.integration.live_checks messages`. The
answers are in [stage_02_checks.csv](../reports/stage_02_checks.csv).

**What is measured:** messages sent, applied, ignored and set aside; tasks created; and seconds from the message
to the task, over 20 repeats, with the middle and the slowest value.

**What this does not show:** a shorter backlog or a saving. The projects are invented. The result is that the
workflow is correct and how fast it reacts.

## The dashboard

Title: **Installation readiness (simulated data)**. One project makes an empty dashboard, so 5 more demo projects
are added, with parts on time, close to the date and late.

| Question | Shown as |
|---|---|
| How many installations can start on time? | Projects by readiness |
| Which ones are blocked, and by how long? | List with owner, latest arrival and days late |
| Is someone working on it? | Open readiness tasks by age |

## Steps

| Step | What | Who | Changes Salesforce? | Status |
|---|---|---|---|---|
| 1 | Simulated ERP, messages, integration and tests | Alan | No | Done |
| 2 | Setup files for the object, fields, rules and Flows, tested in the org without saving | Script, after Alan's approval | No | Done: 60 of 60 parts passed |
| 3 | Create the integration user. [How](crm_setup.md#6-give-the-script-its-own-user) | Alan | 1 user | Done: Salesforce refuses a change and a deletion of an asset |
| 4 | Save the setup | Script, after Alan's approval | 1 object, new fields, 2 Flows | Done: 60 of 60 parts saved. No existing record changed |
| 5 | Run the 11 cases and measure | Script, after Alan's approval | Demo records only | Cases 1 to 6 and 8 to 10 passed; 11 is open |
| 6 | Open Flow 1 in Flow Builder, run Debug, and build the report and dashboard | Alan | 1 report, 1 dashboard | Open |

**Undo:** switch off both Flows first, then delete the demo requirements and tasks, then the new object and fields.
The 151 public records are not touched in any step.

## Left out for now

Crew conflicts, costs, approval of a new target date, and messages from Salesforce back to the ERP. The same object
and rule can take crews and site work later.

## What the test in step 2 showed, and what is still open

Salesforce accepted the latest arrival, calculated from open requirements only, and both Flows. A copy with a wrong
field name in each Flow was refused, so the test does check them.

Only the live cases in step 5 can show the rest:

- *Shown on 25 December 2026:* a change in a requirement also starts the Flows of its project.
- *Shown on 25 December 2026:* the Flow can create a task when the integration user has no right to do so.
