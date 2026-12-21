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