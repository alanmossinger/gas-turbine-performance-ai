-- The grain: one row is one unit in one hour, in local standard time.
-- The build stops if an hour appears twice (PRIMARY KEY) or if a row has no
-- matching unit or day (REFERENCES).
CREATE TABLE fact_unit_hour (
    unit_key              VARCHAR NOT NULL REFERENCES dim_unit (unit_key),
    date                  DATE NOT NULL REFERENCES dim_date (date),
    hour                  INTEGER NOT NULL,
    operating_time_h      DOUBLE,
    gross_load_mw         DOUBLE,
    gross_energy_mwh      DOUBLE,
    heat_input_mmbtu      DOUBLE,
    co2_short_tons        DOUBLE,
    nox_lb                DOUBLE,
    nox_rate_lb_per_mmbtu DOUBLE,
    heat_input_flag       VARCHAR,
    nox_rate_flag         VARCHAR,
    PRIMARY KEY (unit_key, date, hour)
);

INSERT INTO fact_unit_hour
SELECT
    CAST("facilityId" AS VARCHAR) || '-' || "unitId",
    CAST("date" AS DATE),
    "hour",
    "opTime",
    "grossLoad",
    -- Load is an average while running, so energy needs the part of the hour it ran.
    CASE WHEN "opTime" = 0 THEN 0 ELSE "grossLoad" * "opTime" END,
    "heatInput",
    "co2Mass",
    "noxMass",
    "noxRate",
    "heatInputMeasureFlg",
    "noxRateMeasureFlg"
FROM epa_hourly;
