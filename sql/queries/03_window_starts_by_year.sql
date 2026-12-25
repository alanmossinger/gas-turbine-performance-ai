-- WINDOW FUNCTION: how often did each unit start?
-- LAG looks at the same unit's previous hour. Off before and on now is a start.
-- A stop and restart without a full hour off in between is not counted.
WITH hours AS (
    SELECT
        unit_key,
        date,
        operating_time_h,
        LAG(operating_time_h) OVER (
            PARTITION BY unit_key ORDER BY date, hour
        ) AS previous_hour
    FROM fact_unit_hour
)
SELECT
    h.unit_key,
    d.year,
    COUNT(*) AS starts
FROM hours AS h
JOIN dim_date AS d ON d.date = h.date
WHERE h.operating_time_h > 0 AND h.previous_hour = 0
GROUP BY h.unit_key, d.year
ORDER BY h.unit_key, d.year;
