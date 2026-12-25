-- AGGREGATION: running hours, energy and heat rate of each unit in each year.
-- Heat rate is total fuel over total energy. The average of the hourly heat
-- rates would give an hour at low load the same weight as an hour at full load.
-- FILTER leaves out the hours when the fuel reading was wrong, from both totals.
SELECT
    f.unit_key,
    d.year,
    ROUND(SUM(f.operating_time_h)) AS running_hours,
    ROUND(SUM(f.gross_energy_mwh)) AS energy_mwh,
    ROUND(
        1000 * SUM(f.heat_input_mmbtu) FILTER (
            WHERE f.issue NOT IN ('fuel meter fault', 'impossible heat rate')
        ) / SUM(f.gross_energy_mwh) FILTER (
            WHERE f.issue NOT IN ('fuel meter fault', 'impossible heat rate')
        )
    ) AS heat_rate_btu_per_kwh
FROM fact_unit_hour AS f
JOIN dim_date AS d ON d.date = f.date
GROUP BY f.unit_key, d.year
ORDER BY f.unit_key, d.year;
