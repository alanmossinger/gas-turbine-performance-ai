-- JOIN: how close does each unit get to its rated capacity?
SELECT
    p.plant_name,
    u.epa_unit_id,
    u.nameplate_mw,
    MAX(f.gross_load_mw) AS highest_load_mw,
    ROUND(100 * MAX(f.gross_load_mw) / u.nameplate_mw, 1) AS percent_of_nameplate
FROM fact_unit_hour AS f
JOIN dim_unit AS u ON u.unit_key = f.unit_key
JOIN dim_plant AS p ON p.epa_plant_id = u.epa_plant_id
GROUP BY p.plant_name, u.epa_unit_id, u.nameplate_mw
ORDER BY p.plant_name, u.epa_unit_id;
