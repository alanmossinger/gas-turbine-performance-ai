# 0006: Salesforce is the master, and it issues the enterprise ID

Status: accepted, 2026-12-25

## Context
The load used to update every record on every run. A value corrected in Salesforce was lost at the next
load. Shared records also had no ID of their own, only the IDs of EIA and EPA.

## Options considered for the load
1. Update every record, as before.
2. Update only fields that no person has changed. This needs a history of who changed what.
3. Add new records only, and list every difference as a proposal.

## Options considered for the ID
1. A text field, filled in by the Python code. It can be moved to another org, but Python would
   then be the issuer.
2. An auto number field in Salesforce. Nobody can type, change or reuse it. A new org would start
   again.
3. The Salesforce record ID. It exists already, but it is different in every org.

## Choice
Load option 3 and ID option 2.

## Reason
- A master that a script can overwrite is not a master.
- Public data changes about once a year, so a short list of proposals is enough.
- A record typed in by a person gets its ID at once, with no extra code.
- The unique source IDs stay, so the same record is still never added twice.

## Cost
- A correction in the public data does not reach Salesforce by itself. A person has to read the list.
- The numbers have gaps, and they cannot be moved to another org. Moving would need a text field.
