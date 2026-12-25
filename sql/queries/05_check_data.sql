-- DATA CHECK: every line should count 0 problems.
SELECT 'days without 24 hours' AS problem, COUNT(*) AS found
FROM (
    SELECT unit_key, date FROM fact_unit_hour
    GROUP BY unit_key, date HAVING COUNT(*) <> 24
) AS short_days
UNION ALL
SELECT 'running with no load or fuel', COUNT(*)
FROM fact_unit_hour
WHERE operating_time_h > 0 AND (gross_load_mw IS NULL OR heat_input_mmbtu IS NULL)
UNION ALL
SELECT 'fuel or load while off', COUNT(*)
FROM fact_unit_hour
WHERE operating_time_h = 0 AND (gross_load_mw > 0 OR heat_input_mmbtu > 0)
UNION ALL
SELECT 'operating time outside 0 to 1', COUNT(*)
FROM fact_unit_hour
WHERE operating_time_h IS NULL OR operating_time_h < 0 OR operating_time_h > 1
UNION ALL
SELECT 'units with no hours', COUNT(*)
FROM dim_unit AS u
LEFT JOIN fact_unit_hour AS f ON f.unit_key = u.unit_key
WHERE f.unit_key IS NULL;
