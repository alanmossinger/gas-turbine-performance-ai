-- One row per plant.
CREATE TABLE dim_plant (
    epa_plant_id  BIGINT PRIMARY KEY,
    eia_plant_id  BIGINT,
    plant_name    VARCHAR NOT NULL,
    operator_id   VARCHAR,
    operator      VARCHAR,
    latitude_deg  DOUBLE,
    longitude_deg DOUBLE
);

INSERT INTO dim_plant
SELECT DISTINCT
    epa_plant_id,
    eia_plant_id,
    plant_name,
    operator_id,
    operator,
    latitude_deg,
    longitude_deg
FROM unit_registry;
