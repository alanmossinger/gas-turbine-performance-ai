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
    state                 VARCHAR NOT NULL,
    issue                 VARCHAR NOT NULL,
    fit_for_model         BOOLEAN NOT NULL,
    PRIMARY KEY (unit_key, date, hour)
);

INSERT INTO fact_unit_hour
SELECT
    CAST(epa_plant_id AS VARCHAR) || '-' || epa_unit_id,
    CAST(date AS DATE),
    hour,
    operating_time_h,
    gross_load_mw,
    gross_energy_mwh,
    heat_input_mmbtu,
    co2_short_tons,
    nox_lb,
    nox_rate_lb_per_mmbtu,
    heat_input_flag,
    nox_rate_flag,
    state,
    issue,
    fit_for_model
FROM unit_hours;
