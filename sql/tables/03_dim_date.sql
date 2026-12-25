-- One row per day that has hourly data.
CREATE TABLE dim_date (
    date       DATE PRIMARY KEY,
    year       INTEGER NOT NULL,
    quarter    INTEGER NOT NULL,
    month      INTEGER NOT NULL,
    is_weekend BOOLEAN NOT NULL
);

INSERT INTO dim_date
SELECT
    day,
    EXTRACT(YEAR FROM day),
    EXTRACT(QUARTER FROM day),
    EXTRACT(MONTH FROM day),
    EXTRACT(DOW FROM day) IN (0, 6)  -- 0 is Sunday, 6 is Saturday
FROM (SELECT DISTINCT CAST(date AS DATE) AS day FROM unit_hours) AS days;
