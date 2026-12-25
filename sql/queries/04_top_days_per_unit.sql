-- TOP N PER GROUP: the three days when each unit produced the most energy.
WITH days AS (
    SELECT unit_key, date, SUM(gross_energy_mwh) AS energy_mwh
    FROM fact_unit_hour
    GROUP BY unit_key, date
),
ranked AS (
    SELECT
        unit_key,
        date,
        energy_mwh,
        ROW_NUMBER() OVER (
            PARTITION BY unit_key ORDER BY energy_mwh DESC, date
        ) AS place
    FROM days
)
SELECT unit_key, place, date, ROUND(energy_mwh, 1) AS energy_mwh
FROM ranked
WHERE place <= 3
ORDER BY unit_key, place;
