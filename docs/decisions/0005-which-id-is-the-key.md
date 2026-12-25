# 0005: Each table uses its source's own ID, and the crosswalk links them

Status: accepted, 2026-12-25

## Context
EPA and EIA describe the same machines with different IDs, and they do not count the same
thing. EPA counts units, where fuel is burned. EIA counts generators, where electricity is made.
In the EPA-EIA crosswalk:

- Only 3,277 of 4,999 linked EPA units match one generator one-to-one.
- 3,294 units have a different name in the two systems. EPA's `**12` is EIA's `P12`.
- A unit name alone is not unique. In Florida, "1" is used at 12 plants.

One example: EPA's unit 5 at the McIntosh plant is two EIA generators, a gas turbine (`5CT`) and
a steam turbine (`5ST`).

## Options considered
1. The EPA plant and unit ID everywhere.
2. The EIA plant and generator ID everywhere.
3. The ID of the source that defines each table, with the crosswalk as the link.
4. A new project ID for every machine, with a table that maps it to every source ID.

## Choice
Option 3.

| Table | Key | Example |
|---|---|---|
| Unit registry and hourly data | EPA plant ID + EPA unit ID (`unit_key`) | `56799-1` |
| Golden record and CRM assets | EIA plant ID + EIA generator ID (`generator_key`) | `676-5ST` |

The plant ID is always part of the key.

## Reason
- The hourly data is measured per EPA unit. Splitting it between generators would invent numbers.
- Capacity and start year belong to a generator, and so does a service contract. EIA's list is
  the more complete one for generators.
- Both IDs are public and stable, so a reload updates the same records. The CRM load relies on it.
- Option 4 is the right answer for a company with several systems. With two public sources it
  adds a table to maintain and solves nothing yet. `architecture.md` shows that design.

## Consequences
- `56799-1` looks the same as a unit key and as a generator key, but the two are different
  things. A join between them must go through the crosswalk.
- The registry build stops if a unit has more than one generator. That is fine for simple cycle
  units. Combined cycle units would need a separate link table.
- If an agency renumbers a plant, the key changes. The old and new keys must then be linked.
- When a third system arrives, such as an ERP, this decision should be replaced by option 4.
