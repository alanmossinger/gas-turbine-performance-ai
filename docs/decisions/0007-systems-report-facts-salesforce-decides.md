# 0007: Other systems report facts, and Salesforce decides the readiness

Status: accepted, 2026-12-25

## Context
A late part in the ERP must change the readiness of an installation project and create one task. Someone has to
compare the arrival date with the target date. The arrival date belongs to the ERP, and the target date to
Salesforce.

## Options considered for the rule
1. The ERP or the Python integration decides and writes "Blocked" into the project.
2. Salesforce stores what each project needs and when it arrives, and a Flow decides.
3. A formula field in Salesforce, without a Flow for the readiness.

## Options considered for the messages
1. The ERP calls Salesforce directly.
2. Platform events, Salesforce's own message service.
3. The ERP writes messages to an outbox. The integration sends each one by its unique key.

## Choice
Rule option 2 and message option 3.

## Reason
- A person can move the target date in Salesforce. With rule option 1, nobody would check the parts again.
- Crews and site work can use the same table and the same rule later.
- The integration needs no right to change a project.
- A formula always shows the current state, but a task must be created at the moment of the change.
- An outbox keeps the messages when Salesforce is down, and they can be sent again safely. Platform events need
  a program that listens all the time, which a laptop project does not have.

## Cost
- One more object in Salesforce, and one row for each thing a project needs.
- The rule lives in a Flow, so it needs its own tests in the org. The Python tests cannot cover it.
- Messages are sent when the integration runs, not at once.
