# Salesforce as the master

**Status: approved on 25 December 2026, and the setup is in the practice org.** The add-only load is built and
tested. The Salesforce fields and objects are files in [`salesforce/`](../salesforce). The table under "Steps" shows
what is done.

## The problem

Until now the golden record on a laptop was the master. The load copied it to Salesforce and **overwrote
anything a person had corrected there**. A master that a script can overwrite is not a master.

## The design in five rules

1. **Salesforce keeps the approved record.** The local golden record only prepares new ones.
2. **A load adds what is missing and changes nothing else.** Where the public data now says something
   different, the check lists a proposal and Salesforce keeps its value.
3. **Salesforce issues the enterprise ID.** It never changes and carries no meaning.
4. **Every other system keeps its own ID,** linked through the System Reference table.
5. **Invented records never touch public ones.** Salesforce itself refuses the link.

## Data model

```mermaid
erDiagram
    ACCOUNT ||--o{ ASSET : "operates"
    ACCOUNT ||--o{ OPPORTUNITY : "demo only"
    ACCOUNT ||--o{ INSTALLATION_PROJECT : "demo only"
    OPPORTUNITY |o--o{ INSTALLATION_PROJECT : "leads to"
    ASSET |o--o{ INSTALLATION_PROJECT : "is installed by"
    ACCOUNT |o--o{ SYSTEM_REFERENCE : "is known as"
    ASSET |o--o{ SYSTEM_REFERENCE : "is known as"
    OPPORTUNITY |o--o{ SYSTEM_REFERENCE : "is known as"
    INSTALLATION_PROJECT |o--o{ SYSTEM_REFERENCE : "is known as"

    ACCOUNT {
        autonumber Enterprise_ID "CUST-000001"
        text EIA_Operator_ID "kept"
        picklist Record_Source "Public data or Demo"
    }
    ASSET {
        autonumber Enterprise_ID "AST-000001"
        text EIA_Generator_Key "kept"
        number Capacity_MW
        number Start_Year
        picklist Record_Source
    }
    OPPORTUNITY {
        autonumber Enterprise_ID "OPP-000001"
        picklist Record_Source
    }
    INSTALLATION_PROJECT {
        autonumber Enterprise_ID "PRJ-000001"
        date Target_Date
        picklist Readiness
    }
    SYSTEM_REFERENCE {
        text Reference_Key "unique: EIA|Asset|676-5ST"
        picklist Source_System
        text Source_Record_ID
        picklist Matched_By
        picklist Status
        date Valid_From
        date Valid_To
    }
```

An asset here is one EIA generator: a position at a plant, not a machine with a serial number.

## Three kinds of ID

| ID | Example | Issued by | Used for |
|---|---|---|---|
| Record ID | 18 letters and digits | Salesforce, different in every org | Links inside one org |
| Source ID | `676-5ST` | EIA, EPA, the ERP and others | Finding the record that a system means |
| Enterprise ID | `AST-000042` | Salesforce, once | The one name shared by all systems |

## Who owns each field

| Field | Created and corrected in | Can the load change it? |
|---|---|---|
| Account name, asset name, capacity, start year | Salesforce, by the data steward | No. It fills them in once, on a new record |
| Enterprise ID | Salesforce, automatic | No. Nobody can |
| EIA operator ID and generator key | EIA | No |
| Record source | Salesforce, set when the record is added | No |
| Opportunity stage, project target date | Salesforce, by the owner of the deal or project | No |
| Project readiness | Salesforce, from rules in stage 5 | No |
| Orders, costs, detailed schedule, crews | The simulated ERP, project, calendar and finance systems | Not stored in Salesforce |
| Hourly operation and monthly EIA lists | Local files and the SQL database | Not stored in Salesforce |

## Which value wins

1. A value already in Salesforce stays until a person changes it.
2. For a new record, EIA wins when EPA agrees within 5% on capacity and is less than 2 years apart.
3. When they disagree, a rule or the AI agent proposes, and a person decides.
4. A missing or impossible value holds the record back.

## Who does what

| Task | Data steward | Business owner | Integration | AI agent |
|---|---|---|---|---|
| Add a record with no conflict | Informed | | Does it | |
| Decide a conflict | **Decides** | Consulted | | Proposes |
| Correct a master value | **Does it** | Approves | Never | Proposes |
| Link an ID by exact match | Informed | | Does it | |
| Link an ID with no exact match | **Decides** | Consulted | | Proposes |
| Retire a link or a record | **Does it** | Approves | Never | |

In this project Alan plays both the steward and the business owner. In a company they are two people.

## What goes into System Reference

| Reference | Number | Why |
|---|---|---|
| EIA operator to account | 16 | Exact ID |
| EIA generator to asset | 135 | Exact ID |
| EPA unit to asset | 26 | Only where one unit is exactly one generator |

EPA's list has 123 units linked to these 135 generators. The other 97 share a generator or feed
several. They are **related, not the same thing**, so they get no identity link.

## Access

The script runs as a System Administrator today. The org has one unused integration license, so the
script can get its own user with this permission set:

| Object | Read | Add | Change | Delete |
|---|---|---|---|---|
| Account, Asset, System Reference | Yes | Yes | No | No |
| Opportunity, Installation Project | Yes | No | No | No |

After that, a script that tries to overwrite a master value is refused by Salesforce, not only by the
code. Other systems will not change a project either. They report what it needs, and
Salesforce decides. See [the late part workflow](late_part_workflow.md).

The person who corrects records gets a second permission set, Master Data Steward. Without it, not even an
administrator sees the new fields, because fields created from files start hidden. Alan's user has
it since step 2.

## Steps

Each step is previewed, approved and read back before the next one.

| Step | What | Who | Salesforce changes | Status |
|---|---|---|---|---|
| 1 | Create the enterprise ID on Account, Asset and Opportunity | From files, approved by Alan | 3 fields | Done: 195 records, no number empty or repeated |
| 2 | Test the setup files against the org without saving, then deploy them | Script, after Alan's approval | 2 objects, 3 fields, 1 shared list, 10 rules, 2 permission sets, 2 tabs, 2 page layouts | Done |
| 3 | Mark the 151 existing records as public data, accounts first | Script, after Alan's approval | 151 updates | Done: 151 marked, 0 refused |
| 4 | Add the system references | Script, after Alan's approval | 177 new records | Done: 177 added, a second run added 0 |
| 5 | Create one demo customer, turbine, opportunity and project | Script, approved by Alan | 4 records | Done |
| 6 | Create the integration user and switch the connection to it. [How](crm_setup.md#6-give-the-script-its-own-user) | Alan | 1 user | Open |
| 7 | Correct one value in Salesforce, run the load again, and check that it stays | Script, approved by Alan | 1 value, then restored | Done: the correction stayed |

```
python -m gtperf.integration.setup_crm              # step 2: test, nothing saved
python -m gtperf.integration.setup_crm deploy       # step 2: test, then save
python -m gtperf.integration.migrate                # steps 3 and 4: preview
python -m gtperf.integration.migrate mark           # step 3
python -m gtperf.integration.migrate references     # step 4
python -m gtperf.integration.live_checks demo       # step 5
python -m gtperf.integration.live_checks access     # step 6: must be refused
python -m gtperf.integration.live_checks correction # step 7, run as an administrator
python -m gtperf.integration.live_checks rules      # tries bad records, keeps none
```

Every number in the preview must match this table before anything is written.

## How to undo it

| Step | Undo |
|---|---|
| 1 and 2 | Delete the new fields and objects in Object Manager. Possible only before other systems use the enterprise IDs, because deleted numbers do not come back |
| 3 | Empty the field on the records in the saved list |
| 4 | Delete the records in the saved list, by reference key |
| 5 | Delete the four demo records, the project first |
| 6 | Switch the connection back and deactivate the user |

Before step 3, the current records are saved to a local file.

## Done when

- Every one of the 151 records has one enterprise ID, and no ID appears twice.
- A second run adds 0 records.
- No asset, project or reference is without its parent.
- All values match after the read-back.
- A correction made in Salesforce is still there after the load runs again.
- Salesforce refuses a demo project on a public operator, and a change made by the integration user.

## Limits

- One practice org. A company would test in a sandbox first, then deploy to production.
- All accounts in the org get a number, also the 13 samples that came with it. They stay without a
  record source, so they are not part of the project.
- Enterprise IDs can have gaps, because a refused record may use up a number.
- If this practice org is lost, the enterprise IDs are lost with it. A real production org is backed up.
- There is no Site object yet. The plant is part of the asset name and of the EIA key.
- Approval inside Salesforce comes in stage 3. Until then the steward edits the record directly.
