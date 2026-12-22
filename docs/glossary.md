# Glossary

## Acronyms

| Acronym | Stands for | What it means here |
|---|---|---|
| API | Application programming interface | A way for one program to ask another for data over the web; EPA and Open-Meteo are pulled through their APIs. |
| BI | Business intelligence | Dashboards and reports that business users read, usually on top of a warehouse. |
| CAMPD | Clean Air Markets Program Data | The EPA dataset with hourly load, heat input, and emissions per unit. |
| CDC | Change data capture | Reading a database's own change log (inserts, updates, deletes) so a copy stays in step without re-reading everything. |
| CRM | Customer relationship management | The system that holds customers, contacts, opportunities, and service cases. |
| CSV | Comma-separated values | A plain text table format; easy to read, but every reader has to guess the column types. |
| EIA | Energy Information Administration | The US agency whose form EIA-860 lists every generator with its capacity and type. |
| ELT | Extract, load, transform | Land the data as delivered first, then clean and reshape it inside the platform. This project works this way. |
| EPA | Environmental Protection Agency | The US agency that publishes CAMPD. |
| ERP | Enterprise resource planning | The system that runs money and materials: orders, invoices, contracts, the material master. |
| ETL | Extract, transform, load | Clean and reshape the data before it lands in the target. |
| HTTP | Hypertext Transfer Protocol | The rules a browser or program uses to request a URL; a reply carries a status code (200 OK, 429 too many requests, 500 server error). |
| JSON | JavaScript Object Notation | A nested text format most web APIs return; converted to tables on the way in. |
| KPI | Key performance indicator | A figure a business tracks against a target, such as heat rate or availability. |
| ML | Machine learning | Models that learn patterns from data instead of following hand-written rules. |
| MW | Megawatt | Unit of electric power; 1 MW = 1,000 kW. Nameplate capacity is given in MW. |
| OEE | Overall equipment effectiveness | A factory KPI: availability x performance x quality, as one percentage per machine or line. |
| REST | Representational state transfer | A common style of web API: each URL is a resource, read with plain HTTP requests. |
| SHA-256 | Secure Hash Algorithm, 256-bit | A fingerprint of a file; any change to the file gives a different value. Stored in the manifest. |
| SQL | Structured Query Language | The standard language for asking questions of tables in a database. |
| URL | Uniform resource locator | A web address. |
| BOM | Bill of materials | The list of parts and quantities that make up a product. |
| CAMD | Clean Air Markets Division | The EPA group behind CAMPD; the prefix on the EPA columns in the crosswalk. |
| MDM | Master data management | The rules, roles, and tools that keep master data agreed across systems. |
| SCD | Slowly changing dimension | A rule for handling attributes that change over time, such as a plant's operator. |

## Stage 1: Data zones and platforms


Term	One-sentence definition	Where it is in this repo	Common mistake
Data zones (bronze / silver / gold)	Data moves through layers: an exact copy of the source, then cleaned and joined, then ready for a specific use.	data/raw/ → data/interim/ → data/processed/	Cleaning data on the way in.

Schema-on-write vs. schema-on-read	Either the structure is enforced when data is stored, or it is applied only when someone reads the data.	Raw Parquet files are schema-on-read. The Stage 4 data contract makes interim/ schema-on-write.

Data warehouse	A database of structured, modeled tables (facts and dimensions), queried with SQL, built for reporting.	The DuckDB star schema in Stage 3 is a small warehouse.
Warehouse: structured data, stable questions, many BI users, strict figures. Monthly service revenue from the ERP is a typical case. It's weak for raw high-frequency sensor data and for ML on large data volumes.

Data lake	Cheap file storage that keeps data in any format at any volume, with structure applied when read.	data/raw/: files by source, unit and year
Lake: large volumes, mixed formats (time series, logs, PDFs of inspection reports, images), exploratory data science, cheap long-term storage. It's weak for business reporting without a curated layer on top.

Lakehouse	Open files on lake storage plus a table layer (versioning, transactions, schema enforcement), so SQL reporting and ML work on the same copy of the data.	DuckDB querying the Parquet files in processed/ directly is the small version.
Lakehouse: you need both and don't want to keep two copies in sync. Most new platforms are built this way, on a cloud data platform such as Snowflake, Databricks or Microsoft Fabric. Many companies still keep an older warehouse alongside it for finance reporting.

# How large companies do this?

Energy service business: turbine sensor data arrives in the lake (bronze) from historians. It's cleaned and linked to the asset master (silver). Gold tables feed a fleet heat rate dashboard and the monitoring models. Contract and service revenue stay in a warehouse fed by ERP and CRM.
Global manufacturer: each plant's machine and quality data lands in one shared lake with the same zones in every plant. Gold tables give one OEE (overall equipment effectiveness) figure that means the same thing in all 30 plants. The material master and bill of materials come from ERP into curated tables.

# Example: The business problem is having one trusted set of numbers for reporting, while keeping large, messy operating data cheap enough to store and use for models.
A warehouse is the right tool when the data is structured and the questions are stable, such as service revenue or plant KPIs that many people read and finance signs off.
A lake is the right tool when you have large volumes in mixed formats, such as sensor time series, logs and inspection reports, and you don't yet know every question you'll ask.
A lakehouse is the right tool when reporting and ML need the same data, because it adds warehouse-style controls on top of cheap lake storage, so there's one copy and nothing drifts out of sync.
In this project I'd use the lakehouse pattern at small scale, Parquet files in zones queried with DuckDB, because the same hourly data feeds both the SQL star schema and the models.


## Stage 2: Getting data in

| Term | One-sentence definition | Where it is in this repo | Common mistake |
|---|---|---|---|
| System of record | The one system whose value wins when copies of the same data disagree. | EIA-860 for generator capacity (190.4 MW for Greenland, vs. 184.1 MW in EPA); EPA CAMPD for hourly load and emissions. | Treating the data platform as the system of record and fixing errors there instead of at the source. |
| ETL vs. ELT | ETL transforms data before loading it into the target; ELT loads it as delivered and transforms it inside the platform. | ELT: `ingest.py` saves as-delivered tables to `data/raw/`; cleaning comes later into `data/interim/`. | Putting business rules in the ingest step, so a rule change means downloading everything again. |
| Full vs. incremental load | A full load reloads everything each run; an incremental load fetches only what is new or changed. | `pull_if_missing` skips plant-years already on disk (second run: 1 second). Gap: revised years are not detected. | Loading "new rows only" and missing updates and deletes. |
| Change data capture (CDC) | Reading a source database's change log (inserts, updates, deletes) so the target follows the source without re-reading it. | Not used: public APIs give no change log. The manifest checksums are the closest stand-in. | Calling a "last modified" filter CDC; it misses rows deleted in the source. |
| Metadata and lineage | Metadata is data about data (source, time, rows, schema); lineage is the trail from a number back to its source through every step. | `data/raw/MANIFEST.json`: URL, pull time, row count, and SHA-256 per file. | Keeping lineage only in a hand-drawn diagram, which drifts; it should be written by the code. |

### How large companies do this?

Energy service business: the ERP is the system of record for contracts and invoices,
the CRM for customers, the historian for sensor data. Each lands in the platform
as delivered (ELT), with incremental or CDC loads for large tables and full reloads
for small reference lists. An auditor can trace a heat rate in a customer report
back to the source file.

Global manufacturer: the ERP owns the material master and bill of materials; CDC
carries their changes to every plant's reporting the same day. Machine counts from
each plant load incrementally every hour, and lineage lets the team trace a wrong
efficiency (OEE) figure back to one plant's feed.

#### Which load method for which data

Both kinds of company use every method; the choice follows the data, not the company.

| Data | Energy service business | Global manufacturer | Method, and why |
|---|---|---|---|
| Contracts, invoices, orders (ERP) | Service contracts, parts orders, invoices | Sales and purchase orders, costs | CDC where the ERP allows it (large tables, many updates, deletes must be caught); otherwise nightly incremental. |
| Customers, opportunities, cases (CRM) | Customer sites, renewals, service cases | Distributors, key accounts | Incremental through the CRM's API (records changed since the last run). |
| Master and reference data | Asset master: turbine, site, contract | Material master, bill of materials, plant list | Full reload if small; CDC for a large master that every plant depends on. |
| Sensor and machine data | Turbine sensors from many customer sites | Machine counts and quality checks per line | Incremental by time window, pure ELT: land raw, clean later. |
| Finance reporting | Service revenue, contract margin | Plant cost, product margin | Often still ETL into an older warehouse: strict figures, fixed reports. |

Where they differ: the energy service business's hardest data is sensor data from
customer sites (gaps, varied historians), so incremental loads, retries, and lineage
matter most, and its key master is the asset master shared by CRM and ERP. The
manufacturer's hardest data is the material master used by every plant at once, so
CDC from the ERP and the same rules in every plant matter most.

In one sentence: I choose the load method per source, not per company. Large,
frequently updated ERP tables get CDC; CRM data gets incremental API loads; small
reference lists get full reloads; sensor data lands raw and loads by time window.

Check question: "ETL or ELT: which would you choose here, and why?"

This is a model answer of about 90 seconds when spoken:

The business problem is a performance model that will keep changing: how I clean the data, which hours count as steady state, how I correct for weather. Those rules will be revised many times, and every revision has to be applied to the full six-year history.

So I'd choose ELT. I land each source exactly as delivered in a raw zone: EPA hourly data, weather, the crosswalk and EIA-860. Each file gets a checksum in a manifest. All cleaning and business rules run afterwards, inside the platform. When a rule changes, I rebuild the clean tables from raw in minutes instead of spending hours re-downloading against an API limit of about 1,000 calls an hour. The only work I do on the way in is format: converting to Parquet and fixing column types. That isn't business logic.

I'd choose ETL where the target is strict or expensive, or where sensitive fields like customer names or prices must be masked before they land anywhere. In this project storage is cheap, the data is public and the rules change a lot, so ELT is the right fit.

## Stage 2 (part 2): Moving data between systems

| Term | One-sentence definition | Where it is in this repo | Common mistake |
|---|---|---|---|
| Integration styles | The four ways systems share data: file transfer, API call, direct database link, and messages or events. | File transfer: the crosswalk CSV and the EIA-860 ZIP. API: EPA CAMPD and Open-Meteo. No database link or events. | Reaching straight into another team's database because it is quick; it breaks when they change a table. |
| REST API | A web API where each URL is a resource and you ask for it with plain HTTP requests (mostly GET), getting JSON back. | `epa_get_all` and `get_hourly_weather` in `ingest.py`. | Assuming one request returns everything; most APIs page their results. |
| Authentication, pagination, rate limits | The three things every REST pull must handle: proving who you are, fetching results page by page, and staying under the allowed number of calls. | Key: `x-api-key` header read from `.env`. Pages: `page` and `perPage=500` until a short page arrives. Limits: on a 429 or 5xx reply or a dropped connection, `get_with_retry` waits 2, 4, then 8 seconds and tries again (4 attempts in all). | Putting the API key in the code or a notebook, where it ends up in Git. |
| Batch vs. streaming | Batch moves data in scheduled chunks (hourly, nightly); streaming moves each record within seconds of it being created. | Batch: `python -m gtperf.ingest` pulls whole plant-years. | Choosing streaming because it sounds modern; it costs more to build and run, and most decisions do not need seconds. |

### When to use which integration style

| Style | Right choice when | Weak when |
|---|---|---|
| File transfer | Large, periodic extracts; the source can only export files (many ERPs, public datasets). | You need fresh data or row-level changes. |
| API | The source offers one; you need a controlled, documented, authenticated way in. | Huge history backfills: limits and pages make them slow (here, about 1,000 calls an hour). |
| Database link | Your own team owns both sides, inside one platform. | The database belongs to another team or vendor. |
| Messages or events | Many consumers need each change quickly (alarms, order status). | Simple daily reporting; it adds a message broker to run. |

### Batch or streaming?

Batch fits when the decision is made daily or weekly: performance trends, heat rate
degradation, service planning. Streaming fits when someone must act within seconds
or minutes: a turbine trip alarm, a line stop on the factory floor. Many platforms do
both: stream the few signals that need it, batch everything else.

### How large companies do this

Energy service business: the ERP sends a nightly file extract of contracts and
parts; the CRM is pulled through its REST API with a service account; turbine
alarms arrive as events within seconds, while full sensor history is moved in
hourly batches.

Global manufacturer: plants send machine events to a shared message broker for
live line dashboards; the ERP feeds the material master through CDC or files; a
supplier portal is read through an API with rate limits.

In one sentence: I pick the integration style the source supports and the decision
needs: files for big periodic extracts, APIs for controlled access, events only
where someone must act within minutes, and batch for everything else.


## Stage 3: Master data and data modeling

The problem: three sources describe the same turbine and disagree. The EPA gives
Greenland unit 1 a capacity of 184 MW and a start date of January 2011; the EIA gives
190.4 MW and June 2011. Until one agreed record exists, every report can show a
different number. Master data is that agreed record.

### Master data terms

| Term | One-sentence definition | Where it is in this repo | Common mistake |
|---|---|---|---|
| Master data | The shared, slowly changing record of the things a business runs on: assets, customers, materials. | `data/interim/unit_registry.parquet`, one row per turbine, built by `master_data.py`. | Letting each team keep its own list of assets. |
| Reference data | Short lists of allowed codes that other data points to. | EIA codes: `NG` (natural gas), `GT` (simple-cycle gas turbine). | Typing free text ("Nat. Gas", "gas") instead of using the code. |
| Transaction data | Records of events or measurements over time; many rows, always growing. | Hourly load and heat input from the EPA. | Repeating master data, such as the operator, on every row. |
| Golden record | The one best version of a record, taking each field from its chosen source. | The registry: capacity and operator from the EIA, location from the EPA, both start dates kept. | Choosing one source for everything instead of deciding field by field. |
| Cross-reference (xref) | A table that maps one system's ID for a thing to another system's ID. | The EPA-EIA crosswalk, read by `unit_generator_links`. | Joining on names. The EPA says "Vandolah Power Project"; the EIA says "Vandolah Power Station". |
| Data domain | A subject area with its own rules and owner: customer, asset, product, material, supplier. | This project has one, the asset domain. | Organizing data by IT system instead of by business subject. |
| Data owner | The business person accountable for what a domain's data means and whether it is right. | Not used: public data. The EPA and the EIA own their sources. | Making IT the owner. IT runs the system; the business owns the meaning. |

### Data modeling terms

| Term | One-sentence definition | Where it is in this repo | Common mistake |
|---|---|---|---|
| Entity | A thing we keep data about. | Plant, unit, generator. | Treating a unit and a generator as the same thing; one unit can feed two generators. |
| Primary key | The column or columns that identify exactly one row. | `UNIT_KEY`: plant ID plus unit ID. "Unit 1" alone exists at many plants. | Using a name, which can change or repeat. |
| Foreign key | A column that points to the primary key of another table. | To build: the unit key on each hourly row. | Not checking for orphans, rows that point to nothing. |
| Cardinality | How many rows on one side match a row on the other: one-to-one, one-to-many, many-to-many. | `link_type`, set by `add_link_type`. | Joining without checking it; rows multiply and totals double. |
| Normal form | Storing each fact once, in the table it belongs to. | Unit attributes are in the registry, not on every hourly row. | Copying a value to many places, then updating only some of them. |
| Star schema | One fact table in the center, joined directly to descriptive tables around it. | To build: DuckDB with `fact_unit_hour`, `dim_unit`, `dim_plant`, `dim_date`. | Building it before knowing which questions it must answer. |
| Fact and dimension | A fact table holds measurements; a dimension describes what they are about. | To build: hourly load is a fact; plant and operator are dimension attributes. | Adding up a dimension value, such as summing capacity over hours. |
| Grain | What one row of a table stands for, in one sentence. | To build: "one row per unit per hour". | Mixing grains, such as hourly and daily rows, in one table. |
| Slowly changing dimension (SCD) | A rule for what happens when an attribute changes: overwrite it (type 1) or add a new dated row (type 2). | Not built: the registry is one snapshot (EPA 2023, EIA 2024). A plant changing operator would need type 2. | Overwriting, so old results appear under the new operator. |

### The four styles of master data

| Style | How it works | Right choice when |
|---|---|---|
| Registry | Each system keeps its own records; a central table only links the IDs. | Systems cannot be changed and you need links quickly. |
| Consolidation | Copies are combined into a golden record for reporting; the sources stay as they are. | The main need is analysis and reporting. |
| Coexistence | The golden record is also sent back to the sources, which can still be edited. | Several systems must keep working and also agree. |
| Centralized | Records are created and changed in one hub; every other system receives them. | Strict control is needed and the business accepts one process. |

This project uses consolidation. The crosswalk links the IDs, and the registry combines
the chosen fields for analysis. Nothing is written back to the EPA or the EIA.

### How large companies do this

Energy service business: the CRM knows a turbine by customer site, the ERP by equipment
number, and the historian by sensor tag. The asset master links the three, so a service
case, its parts orders, and its sensor data all refer to the same machine.

Global manufacturer: plants may use different numbers for the same bearing. The material
master gives it one number, so the company can see total stock and buy at one price. The
bill of materials then lists which materials go into each product.

### Questions and answers

**Who owns the asset master, and what happens when the CRM and the ERP disagree?**

The business owns it, not IT. In a turbine service company I would expect the owner to be
the head of fleet or service operations, because their contracts and maintenance plans
depend on it. IT runs the system.

When the two disagree, nobody should have to argue case by case, because the rule is
agreed beforehand, field by field. For example, the CRM wins for the customer contact and
the ERP wins for the serial number. The mismatch is logged, someone corrects it in the
system that was wrong, and the correction flows to the others. If no rule covers a field,
the owner decides and the rule is written down.

I did a small version of this. The EPA and the EIA disagree on a turbine's capacity, 184
against 190.4 MW. I chose the EIA, because its form is the register of generators, and I
kept both start dates because they answer different questions.

**Two systems name the same turbine differently. How do you fix it?**

I don't match on names. One plant in my data is "Vandolah Power Project" in one system
and "Vandolah Power Station" in the other, and its unit GT101 is G101. I use a
cross-reference table that maps one ID to the other, and I record how each match was
made, so people know which links to trust. Then I check whether each link is one-to-one.
If a turbine links to two generators, a simple join doubles its hours, so my code stops
with an error. Whatever cannot be matched goes to a person to review.

**What would you test in a master data table?**

The failures that stay silent. First, one row per asset, or totals double. Second, IDs
kept as text, because generator 001 stored as the number 1 no longer matches anything.
Third, the link type, checked against cases where I already know the answer. None of
these mistakes stops the program; each gives a table that looks right and is wrong.

## Stage 3: Master data and data modeling

The problem: three sources describe the same turbine and disagree. The EPA gives
Greenland unit 1 a capacity of 184 MW and a start date of January 2011; the EIA gives
190.4 MW and June 2011. Until one agreed record exists, every report can show a
different number. Master data is that agreed record.

### Master data terms

| Term | One-sentence definition | Where it is in this repo | Common mistake |
|---|---|---|---|
| Master data | The shared, slowly changing record of the things a business runs on: assets, customers, materials. | `data/interim/unit_registry.parquet`, one row per turbine, built by `master_data.py`. | Letting each team keep its own list of assets. |
| Reference data | Short lists of allowed codes that other data points to. | EIA codes: `NG` (natural gas), `GT` (simple-cycle gas turbine). | Typing free text ("Nat. Gas", "gas") instead of using the code. |
| Transaction data | Records of events or measurements over time; many rows, always growing. | Hourly load and heat input from the EPA. | Repeating master data, such as the operator, on every row. |
| Golden record | The one best version of a record, taking each field from its chosen source. | The registry: capacity and operator from the EIA, location from the EPA, both start dates kept. | Choosing one source for everything instead of deciding field by field. |
| Cross-reference (xref) | A table that maps one system's ID for a thing to another system's ID. | The EPA-EIA crosswalk, read by `unit_generator_links`. | Joining on names. The EPA says "Vandolah Power Project"; the EIA says "Vandolah Power Station". |
| Data domain | A subject area with its own rules and owner: customer, asset, product, material, supplier. | This project has one, the asset domain. | Organizing data by IT system instead of by business subject. |
| Data owner | The business person accountable for what a domain's data means and whether it is right. | Not used: public data. The EPA and the EIA own their sources. | Making IT the owner. IT runs the system; the business owns the meaning. |

### Data modeling terms

| Term | One-sentence definition | Where it is in this repo | Common mistake |
|---|---|---|---|
| Entity | A thing we keep data about. | Plant, unit, generator. | Treating a unit and a generator as the same thing; one unit can feed two generators. |
| Primary key | The column or columns that identify exactly one row. | `UNIT_KEY`: plant ID plus unit ID. "Unit 1" alone exists at many plants. | Using a name, which can change or repeat. |
| Foreign key | A column that points to the primary key of another table. | To build: the unit key on each hourly row. | Not checking for orphans, rows that point to nothing. |
| Cardinality | How many rows on one side match a row on the other: one-to-one, one-to-many, many-to-many. | `link_type`, set by `add_link_type`. | Joining without checking it; rows multiply and totals double. |
| Normal form | Storing each fact once, in the table it belongs to. | Unit attributes are in the registry, not on every hourly row. | Copying a value to many places, then updating only some of them. |
| Star schema | One fact table in the center, joined directly to descriptive tables around it. | To build: DuckDB with `fact_unit_hour`, `dim_unit`, `dim_plant`, `dim_date`. | Building it before knowing which questions it must answer. |
| Fact and dimension | A fact table holds measurements; a dimension describes what they are about. | To build: hourly load is a fact; plant and operator are dimension attributes. | Adding up a dimension value, such as summing capacity over hours. |
| Grain | What one row of a table stands for, in one sentence. | To build: "one row per unit per hour". | Mixing grains, such as hourly and daily rows, in one table. |
| Slowly changing dimension (SCD) | A rule for what happens when an attribute changes: overwrite it (type 1) or add a new dated row (type 2). | Not built: the registry is one snapshot (EPA 2023, EIA 2024). A plant changing operator would need type 2. | Overwriting, so old results appear under the new operator. |

### The four styles of master data

| Style | How it works | Right choice when |
|---|---|---|
| Registry | Each system keeps its own records; a central table only links the IDs. | Systems cannot be changed and you need links quickly. |
| Consolidation | Copies are combined into a golden record for reporting; the sources stay as they are. | The main need is analysis and reporting. |
| Coexistence | The golden record is also sent back to the sources, which can still be edited. | Several systems must keep working and also agree. |
| Centralized | Records are created and changed in one hub; every other system receives them. | Strict control is needed and the business accepts one process. |

This project uses consolidation. The crosswalk links the IDs, and the registry combines
the chosen fields for analysis. Nothing is written back to the EPA or the EIA.

### How large companies do this

Energy service business: the CRM knows a turbine by customer site, the ERP by equipment
number, and the historian by sensor tag. The asset master links the three, so a service
case, its parts orders, and its sensor data all refer to the same machine.

Global manufacturer: plants may use different numbers for the same bearing. The material
master gives it one number, so the company can see total stock and buy at one price. The
bill of materials then lists which materials go into each product.

### Questions and answers

**Who owns the asset master, and what happens when the CRM and the ERP disagree?**

The business owns it, not IT. In a turbine service company I would expect the owner to be
the head of fleet or service operations, because their contracts and maintenance plans
depend on it. IT runs the system.

When the two disagree, nobody should have to argue case by case, because the rule is
agreed beforehand, field by field. For example, the CRM wins for the customer contact and
the ERP wins for the serial number. The mismatch is logged, someone corrects it in the
system that was wrong, and the correction flows to the others. If no rule covers a field,
the owner decides and the rule is written down.

I did a small version of this. The EPA and the EIA disagree on a turbine's capacity, 184
against 190.4 MW. I chose the EIA, because its form is the register of generators, and I
kept both start dates because they answer different questions.

**Two systems name the same turbine differently. How do you fix it?**

I don't match on names. One plant in my data is "Vandolah Power Project" in one system
and "Vandolah Power Station" in the other, and its unit GT101 is G101. I use a
cross-reference table that maps one ID to the other, and I record how each match was
made, so people know which links to trust. Then I check whether each link is one-to-one.
If a turbine links to two generators, a simple join doubles its hours, so my code stops
with an error. Whatever cannot be matched goes to a person to review.

**What would you test in a master data table?**

The failures that stay silent. First, one row per asset, or totals double. Second, IDs
kept as text, because generator 001 stored as the number 1 no longer matches anything.
Third, the link type, checked against cases where I already know the answer. None of
these mistakes stops the program; each gives a table that looks right and is wrong.
