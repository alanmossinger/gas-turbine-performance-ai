# Stage 2: Salesforce as the master

In progress. The design is in [salesforce_master.md](../docs/salesforce_master.md).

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

**Bug found by the read-back.** The deploy tool numbers existing records only while the number field is new.
It looked for the field in a list that leaves out hidden fields, and new fields start hidden. A second deploy
could have restarted the numbering. It now reads the field definitions, which include hidden fields.

**Gap found after the marking.** The load did not send the mark. The rule that an asset and its account have the
same source would have refused every new asset of a marked operator. The load now sends the mark.

Of the 195 numbered records, 151 are ours: 16 accounts and 135 assets. The other 44 came with the org.

The deployment shows that Salesforce accepts the files. It does not show that each rule blocks what it should.
That is still to be checked with real records.
