# Stage 0: baseline

Checked on 25 December 2026, starting from commit `f135f58`. No download and no paid AI call.
Salesforce was read, and nothing in it was changed.

**Result:** every number reported before was reproduced, from the local files and from the Salesforce
practice org.

## Numbers

| Measure | Value | Evidence |
|---|---|---|
| Raw files that match their checksum in the manifest | 28 of 28 | Public |
| Generators compared | 206 | Public |
| Generators with a conflict | 84 of 206 | Public |
| Fields in conflict | 89 of 412 (two fields for each generator) | Public |
| Conflicts answered by a rule | 16 of 89 | Public |
| Conflicts studied by the agent | 18 of the other 73 | Public |
| Conflicts not studied yet | 55 of 89 | Public |
| Conflicts settled by a person | 18 of 89 | Public |
| Conflicts a person left undecided | 16 of 89 | Public |
| Generators ready for the CRM | 135 of 206 | Public |
| Test answers right, rules alone | 13 of 15 (0 wrong, 2 missed) | Public, small sample |
| Test answers right, rules and agent | 13 of 15 (1 wrong, 1 missed) | Public, small sample |
| Mean agent cost per run | $0.082 over 25 runs, $2.06 in total | Public |
| Customer matches found | 39 of 39, 0 wrong among 43 records | Simulated |
| Steady hours fit for modeling | 17,828 of 18,909 | Public |
| Asset records in Salesforce | 135 of 135, no duplicate | Practice org |
| Account records in Salesforce | 16 of 16, no duplicate | Practice org |
| Values in Salesforce that match the golden record | 691 of 691 | Practice org |

**Do not mix these up:** 18 conflicts were studied by the agent, and 18 were settled by a person.
They are different sets. The settled ones include answers from the rules, and most of the
agent's answers were "cannot decide".

"No conflict found" for the other 122 generators means the two sources agree within 5% on
capacity and differ by less than 2 years on start year. It does not prove the values are right.

## Tests

179 passed, 0 failed, 0 skipped, in about 10 seconds. No test uses the network or a paid service.
The tests use small invented tables and stand-ins for Claude and Salesforce. One test reads the
real SQL database and is skipped when it has not been built.

Python 3.12.10, pandas 3.1.2, numpy 2.5.5, pandera 0.37.1, duckdb 2.0.1, pyarrow 26.0.1,
anthropic 2.25.0, simple-salesforce 1.12.11, streamlit 1.69.0, pytest 9.2.0.

## Salesforce practice org

Read with a connection that refuses every request except reading.

- It is a free Developer Edition org. Every asset is linked to the right operator account.
- Both external ID fields exist and are marked unique.
- The org also holds 13 accounts and 31 opportunities that this project did not create. They were
  not used or changed.
- There are no custom objects yet. Projects, sites and system references come in Stage 2.
- **The connection runs as a System Administrator.** It can change everything, which is far more
  than the load needs. Stage 2 should give it a limited user.

Both notebooks were also run from start to end, with downloads and data writes blocked. No cell
failed.

## Safety

- No value from the local `.env` file appears in any tracked file or anywhere in the git history.
- The settings present are `EPA_API_KEY`, `ANTHROPIC_API_KEY`, `SALESFORCE_DOMAIN`,
  `SALESFORCE_KEY` and `SALESFORCE_SECRET`. Their values were not shown.

## Not done

- The Salesforce command line tool is not installed. Stage 2 can use it to keep the org's setup
  in files, or do the setup by hand.
- The known problems are listed in [the current state](../docs/current_state.md).

## Reproduce

```
python -m gtperf.integration.crm_check
python -m gtperf.baseline
pytest
```

The first command needs a Salesforce org with the records loaded. The second needs the local data
and decision log. Neither is in the repository.
