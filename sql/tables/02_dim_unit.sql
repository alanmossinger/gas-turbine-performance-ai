-- One row per gas turbine unit.
-- unit_key joins plant and unit, because "unit 1" exists at many plants.
CREATE TABLE dim_unit (
    unit_key                  VARCHAR PRIMARY KEY,
    epa_plant_id              BIGINT NOT NULL REFERENCES dim_plant (epa_plant_id),
    epa_unit_id               VARCHAR NOT NULL,
    eia_generator_id          VARCHAR,
    link_type                 VARCHAR,
    prime_mover               VARCHAR,
    primary_fuel              VARCHAR,
    nameplate_mw              DOUBLE,
    summer_capacity_mw        DOUBLE,
    winter_capacity_mw        DOUBLE,
    commercial_operation_date DATE
);

INSERT INTO dim_unit
SELECT
    CAST(epa_plant_id AS VARCHAR) || '-' || epa_unit_id,
    epa_plant_id,
    epa_unit_id,
    eia_generator_id,
    link_type,
    prime_mover,
    primary_fuel,
    nameplate_mw,
    summer_capacity_mw,
    winter_capacity_mw,
    CAST(commercial_operation_date AS DATE)
FROM unit_registry;
