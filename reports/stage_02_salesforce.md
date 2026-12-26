# Stage 2: Salesforce as the master

The script now has its own limited user. One correction to its permissions still has to be saved. The design is in
[salesforce_master.md](../docs/salesforce_master.md).

## Log

| Date | Step | Result | Evidence |
|---|---|---|---|
| 2026-12-25 | Read-only comparison before any change | 151 records, 691 values, 0 different | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Setup files tested in the org, nothing saved, first run | 42 of 43 parts passed. The license name was the label on screen, not the internal name | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | The same test after the fix | 43 of 43 parts passed | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Org read again after each test | No new object, field or permission set | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | All 195 accounts, assets and opportunities copied to local files | Copy made before the change | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Setup saved, with the three enterprise ID fields | 43 of 43 parts | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Read back: 2 objects, 6 fields on standard objects, 10 rules, 2 permission sets | All there | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | The 195 records compared with the copy | Same records, 0 values different | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Master Data Steward permission set assigned to Alan's user, at his request | 1 assignment | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Enterprise IDs read back | 29 accounts, 135 assets, 31 opportunities: none empty, none repeated | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Our records marked as public data, accounts first | 16 accounts and 135 assets marked, 0 refused | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Read back after the marking | The 151 marks match the undo list; the 44 sample records have none; no other value changed except the dates that Salesforce sets | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Read-only comparison with the golden record, now with the mark | 842 values, 0 different | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | System references added | 177 created, 0 refused: 16 EIA operators, 135 EIA generators, 26 EPA units | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Each reference read back with the record it points to | 177 of 177 as planned, no key repeated | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | The same command run again | 0 created, 177 already there | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Demo chain added and read back: customer `CUST-000030`, turbine `AST-000136`, opportunity `OPP-000032`, project `PRJ-000001` | 4 records, linked to each other and to no public record | `LIVE-PRACTICE-ORG`, with `SIMULATED` records |
| 2026-12-25 | Rule check: 5 correct records | 5 accepted, then undone | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Rule check: 12 bad records, covering all 10 rules, one of them from both sides, and the unique key | 12 refused with the expected message; record counts unchanged | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Asset `54426-GT1`: capacity changed by 1 MW, all 135 assets loaded again | 135 already there, 0 changed; the correction stayed, then the first value was put back | `LIVE-PRACTICE-ORG` |
| 2026-12-25 | Comparison with the golden record afterwards | 842 values, 0 different | `LIVE-PRACTICE-ORG` |

Each case of the last checks is in [stage_02_checks.csv](stage_02_checks.csv).

**Bug found by the read-back.** The deploy tool numbers existing records only while the number field is new.
It looked for the field in a list that leaves out hidden fields, and new fields start hidden. A second deploy
could have restarted the numbering. It now reads the field definitions, which include hidden fields.

**Gap found after the marking.** The load did not send the mark. The rule that an asset and its account have the
same source would have refused every new asset of a marked operator. The load now sends the mark.

**One record, two names.** Asset `AST-000019` is generator `612-PFM3C` for EIA and unit `612-PFM3C` for EPA. Each
system keeps its own ID, and both references lead to the same asset. Here the two IDs happen to look alike.

Of the 195 numbered records, 151 are ours: 16 accounts and 135 assets. The other 44 came with the org.

**How a rule is tried without leaving a bad record.** The bad record goes in a request that is all or nothing, and
its last step always fails. If the rule did not work, Salesforce would still undo everything.

**The first rule check was wrong.** It said that 7 bad records were accepted, among them the same unique key
twice, which cannot be. Salesforce had run the last step before the tested one, so nothing had been tested. The
last step now needs the ID of the tested record, so it cannot run first.

**The limited user.** The script runs as its own user since 25 December 2026. Salesforce refused a change and a
deletion of an asset. Running with real rights showed three things that an administrator never sees:

- The check for a production org read a record that this user may not see, and stopped. It now uses the address of
  the org in that case. Salesforce never puts a word such as `sandbox` in the address of a production org
  ([Metadata API guide](https://developer.salesforce.com/docs/platform/api-metadata/references/meta-types/metadata-mydomainsettings.html)).
- The access check expected the wrong code for a refused change. The change was refused in both runs.
- **Still open:** the user cannot see the account and the description of an asset, so the public-data load and
  `crm_check` stop there. The setup file is corrected, but not saved in the org yet.
