# Learning log

What was done with AI help, and what Alan did and can explain without it. A task is marked done
only when Alan confirms it.

| Stage | Topic | Built with AI help | Done by Alan | Confirmed |
|---|---|---|---|---|
| 0 | Baseline | The baseline script, its tests and the Stage 0 documents | Asked for the new plan and the new repository name | |
| 1 | Records held back when a value is missing | The fixes, their tests and the report | Approved stage 0 and the start of stage 1 | |
| 1 | Do planned gas turbines start on time? | The download, the tables, the report and the tests | Chose to use all 72 monthly files | |
| 2 | Salesforce as the master | The design, the add-only load, the setup files and the tests | Approved stage 1 and the design of stage 2 | |
| 2 | Live checks | The demo chain, the rule and correction checks, the automatic tests on GitHub | Reviewed the project and set the priorities; created the integration user and connected the script to it | |
| 2 | Enterprise ID fields | Created the three fields from files, at Alan's request | Asked for it; approved the access to see them, the marking of 151 records, and the 177 references | |
| 0 | Salesforce basics | Step-by-step instructions | Find one imported asset and explain its IDs | |

## Stage 0 task: read one record in Salesforce

1. Log in to the practice org. Open the App Launcher (the nine dots) and search for **Assets**.
2. Open any Greenland generator. Note the capacity, start year and account.
3. Look at the web address. The long code in it is the **record ID**.
4. Open **Setup**, then **Object Manager**, then **Asset**, then **Fields & Relationships**. Find
   `EIA_Generator_Key__c` and check that it is marked as an external ID and unique.

Then explain in your own words:

- What is the difference between the record ID and the external ID?
- Why will the project add a third one, an enterprise ID?
- Which part of what you saw is data, and which part is metadata?

**Alan's answers:**

*(to be filled in)*

## Stage 2 task 1: create the enterprise ID by hand

On 25 December 2026 these fields were created from files instead. The steps stay here as
the way to do it by hand. The three questions are still open.

Setup > **Object Manager** > **Account** > **Fields & Relationships** > **New**.

1. Choose **Auto Number**, then Next.
2. Field Label: `Enterprise ID`. Field Name: `Enterprise_ID`.
3. Display Format: `CUST-{000000}`. Starting Number: `1`.
4. Tick **Generate Auto Number for existing records**, so the records already there get a number.
5. Tick **External ID**. Next.
6. Leave the field visible. Next, then Save.

Do the same on **Asset** with `AST-{000000}`. Then do **Opportunity** without the steps, with
`OPP-{000000}`. Open one Greenland asset and note its number.

Then explain in your own words:

- Why does Salesforce issue this number, and not the Python code?
- Why is the EIA key kept, now that there is an enterprise ID?
- What would go wrong if the ID contained the plant name?

**Alan's answers:**

*(to be filled in)*

## Stage 2 task 2: follow one record, correct it, and load again

Do this yourself in the practice org. It changes one value and puts it back.

1. Open **Assets** and choose any Greenland generator. Write down its `AST-` number, its EIA key, and the
   record ID in the web address.
2. Run `python -m gtperf.integration.crm_check`. It compares this record with the public data and should show
   no difference.
3. In Salesforce, raise the capacity by 1 and save.
4. Run `python -m gtperf.integration.crm load`, then refresh the record. Is your value still there?
5. Run `python -m gtperf.integration.crm_check`. It should show one difference and end with an error.
6. Put the first value back and run the check again. It should show no difference.

Then explain in your own words:

- Who issues each of the three IDs, and which one would you give to another system?
- Why did loading again not remove your correction?
- Step 5 ends with an error although nothing is broken. Why is that useful?

**What Alan did, with the date and the record:**

*(to be filled in)*

**Alan's answers:**

*(to be filled in)*

## Late part workflow: questions on the design

- Why does the ERP send a date, and not the word "Blocked"?
- A person moves the target date. Why does the project still show the right readiness?
- The same message arrives twice. Name the two places that stop a second task.

**Alan's answers:**

*(to be filled in)*
