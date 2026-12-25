# CRM setup: a free Salesforce Developer Edition org

The project loads the golden record into a free Salesforce org that stands in for a
company's CRM. This is a practice org with public data, not an enterprise system. The
operators are real companies named in public EIA data. They are not customers.

| Project | Salesforce object | Matched on |
|---|---|---|
| Plant operator | Account | `EIA_Operator_ID__c` |
| Generator | Asset, linked to its operator's Account | `EIA_Generator_Key__c` |

Menu names can change between Salesforce releases. If one differs, use the search box in
Setup.

## 1. Create the org

There are two free ways. This project was loaded into the second kind.

- **Developer Edition:** sign up at <https://developer.salesforce.com/signup>, then open
  the link in the confirmation email and set a password.
- **Trailhead Playground:** with a free Trailhead account, open
  <https://trailhead.salesforce.com/users/profiles/orgs>, choose Create Playground, wait a
  few minutes, then choose Launch. A Trailhead account alone is not an org.

Unused orgs can be removed, so sign in from time to time.

## 2. Add four custom fields

Setup > Object Manager > the object > Fields & Relationships > New. Salesforce adds
`__c` to the field name by itself. On the security step, leave the field visible to
System Administrator.

| Object | Field label | Field name | Type | Options |
|---|---|---|---|---|
| Account | EIA Operator ID | `EIA_Operator_ID` | Text, length 20 | Unique, External ID |
| Asset | EIA Generator Key | `EIA_Generator_Key` | Text, length 30 | Unique, External ID |
| Asset | Capacity MW | `Capacity_MW` | Number, 6 digits and 1 decimal | |
| Asset | Start Year | `Start_Year` | Number, 4 digits and 0 decimals | |

Unique and External ID are what stop duplicates. The load checks both before it sends
anything.

## 3. Let the script sign in

The script uses the OAuth client credentials flow, made for one system talking to
another. It needs no user name or password.

1. Setup > External Client App Manager > New External Client App. Enter a name and your
   email.
2. Turn on OAuth. The form asks for a callback URL that this flow does not use; enter
   `https://localhost`.
3. Add the scope **Manage user data via APIs (api)**.
4. Select **Enable Client Credentials Flow**, accept the warning, and create the app.
5. Open the app's **Policies** tab, choose Edit, select the client credentials flow there
   too, and set **Run As** to your own user name. Save.
6. On the app's **Settings** tab, open OAuth Settings and choose **Consumer Key and
   Secret**. Salesforce emails a code before it shows them.

The script has the same access as the Run As user. In a company, this would be a separate
integration user with access to these two objects only.

## 4. Add three lines to `.env`

Type them into the file yourself. Never commit them or paste them into a chat. The domain
is under Setup > My Domain and ends in `.my.salesforce.com`.

```
SALESFORCE_DOMAIN=
SALESFORCE_KEY=
SALESFORCE_SECRET=
```

## 5. Run it

Without the word `load`, nothing is sent.

```powershell
python -m gtperf.integration.crm
```

```powershell
python -m gtperf.integration.crm load
```

Run the load a second time. Every record should say `already there`, and the number of records in
Salesforce should stay the same.

Result on 2026-12-24, when the load still updated existing records:

| Load | Accounts | Assets | Records in the CRM afterwards |
|---|---|---|---|
| First | 15 created | 122 created | 137 |
| Second | 15 updated | 122 updated | 137 |
| After 13 approvals | 1 created, 15 updated | 9 created, 122 updated | 147 |
| Repeated | 16 updated | 131 updated | 147 |
| After 6 more decisions | 16 updated | 4 created, 131 updated | 151 |

The 13 approvals were rule answers, approved as a group. The 6 later answers were
reviewed with their evidence: 5 approved and 1 rejected.

After the second load, the records were read back and compared with what was sent. All 122 assets matched.
One account name differed: EIA's file has a space after it, and Salesforce removes it. The
registry now removes such spaces itself.

## 6. Give the script its own user

The script should not run as an administrator. The practice org has one free integration license for this.
Do it after `setup_crm deploy`, because the permission set comes from there.

1. Setup > Users > **New User**. User License: **Salesforce Integration**. Profile: **Minimum Access - API Only
   Integrations**. Use your own email, and a username that no other Salesforce user has. Save.
2. On the new user's page, find **Permission Set License Assignments**, choose Edit Assignments, tick
   **Salesforce API Integration**, and save.
3. On the same page, under **Permission Set Assignments**, choose Edit Assignments, add **Master Data
   Integration**, and save.
4. External Client App Manager > your app > **Policies** > Edit. Set **Run As** to the new user. Save.

Then check it. Salesforce must refuse both tries:

```powershell
python -m gtperf.integration.live_checks access
```

The `.env` file stays the same. To save new setup files or run the `correction` check, set Run As back to your
own user first, and change it again afterwards. The wording on screen can differ a little.

## What the load does not do

- It never deletes. A generator that was sent and later gets a new conflict keeps its last
  approved values in the CRM.
- Since 2026-12-25 it never changes an existing record, so hand edits stay. `crm_check` lists where
  the public data now differs. See [Salesforce as the master](salesforce_master.md).
