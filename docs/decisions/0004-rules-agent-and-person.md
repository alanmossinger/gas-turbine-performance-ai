# 0004: Rules decide first, the agent investigates, and a person approves

Status: accepted, 2026-12-24

## Context
EPA and EIA disagree on the capacity or start year of 84 Florida generators. That is 89
fields in conflict. Each one needs an answer: keep the EIA value, use the EPA value, both
are right, or cannot decide. Some conflicts follow a clear pattern. Others need a document,
such as an owner's site plan. A wrong value is worse than an open one, because it spreads
to every system that receives the record.

## Options considered
1. Rules only. A person works through everything the rules leave open.
2. An agent for every conflict.
3. Rules first, then an agent for the rest. A person approves every answer.
4. The same, but the agent's confident answers are applied without a person.

## Choice
Option 3.

| Who | Decides | Cannot do |
|---|---|---|
| Rules | Conflicts with a known pattern (16 of 89 fields) | Read documents |
| Agent | Nothing. It proposes an answer with its evidence | Approve, or change the golden record or the CRM |
| Person | Approves, rejects or corrects every proposal, from rules and agent alike | Decide without giving a name, or reject without a reason |
| Ordinary code | Nothing. It applies the person's answers and loads the CRM | Send a generator whose conflict is still open |

Customer records are matched by rules alone, with no agent. On the synthetic customers the
rules found all 39 true matches among 43 records and made no false merge.

## Reason
- Rules are free, give the same answer every time, and are easy to check. An agent run
  costs about $0.08 per case.
- The agent did not beat the rules on accuracy. On the 15 test answers:

  | | Right | Wrong | Missed |
  |---|---|---|---|
  | Rules alone | 13 | 0 | 2 |
  | Rules and agent | 13 | 1 | 1 |

  What the agent adds is the research: it searches the site plans, quotes the page, and
  explains why a conflict cannot be settled. In 7 of its 9 test answers it was right to
  say "cannot decide".
- The one wrong answer is the case against option 4. It came with a reason and a source,
  and only a person's check stands between it and the golden record.
- The limits are in the code, not only in the prompt. The agent's tools can read, and can
  add a proposal to a queue. A test fails if any agent module imports the approval, golden
  record or CRM code.

## Consequences
- A person's time is the bottleneck. The time per decision has not been measured.
- Of the 73 fields the rules left open, the agent has worked on 18. The other 55 wait, and
  their generators are not sent to the CRM.
- The test is small: 15 answers. The labels were drafted with an AI model and checked by
  one reviewer. The conflict rules were written after studying these cases, so their score
  may be lower on another state. One start year label was corrected before the test; under
  the old label the wrong answer would have counted as right.
- When reviewers keep giving the same answer for the same reason, that pattern should
  become a new rule. The agent's share of the work should then shrink.
