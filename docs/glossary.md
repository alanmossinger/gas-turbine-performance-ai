# Glossary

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