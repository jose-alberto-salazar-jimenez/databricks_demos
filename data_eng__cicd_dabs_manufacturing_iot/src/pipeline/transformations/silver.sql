-- =====================================================================================
-- Silver layer: typed, validated entities with data quality expectations.
--   DROP ROW = record removed and counted; plain EXPECT = warn (record kept, violation counted).
--   Expectation metrics are visible in the pipeline UI and the pipeline event log.
-- Target schema: ${catalog_name}.${silver_schema} (<schema>_silver); reads ${catalog_name}.${bronze_schema}.
-- =====================================================================================

-- Sensor telemetry ------------------------------------------------------------------
-- Readings are on whole minutes, so a job rerun within the hour re-sends readings for the same
-- minutes. AUTO CDC (SCD Type 1) keeps one row per (machine_id, sensor_type, event_ts): the latest
-- valid reading wins (a NULL re-send is dropped by value_not_null and does not replace a value).
CREATE TEMPORARY VIEW sensor_readings_typed (
  CONSTRAINT value_not_null   EXPECT (value IS NOT NULL)                                                ON VIOLATION DROP ROW,
  CONSTRAINT known_sensor     EXPECT (sensor_type IN ('temperature', 'vibration', 'pressure', 'power')) ON VIOLATION DROP ROW,
  CONSTRAINT valid_machine_id EXPECT (machine_id RLIKE '^M-[0-9]{3}$')                                  ON VIOLATION DROP ROW,
  CONSTRAINT valid_event_ts   EXPECT (event_ts IS NOT NULL)                                             ON VIOLATION DROP ROW,
  -- Warn only: readings outside the normal operating envelope are kept (they are the interesting ones)
  CONSTRAINT within_operating_range EXPECT (
    CASE sensor_type
      WHEN 'temperature' THEN value BETWEEN 40 AND 90
      WHEN 'vibration'   THEN value BETWEEN 0 AND 5
      WHEN 'pressure'    THEN value BETWEEN 80 AND 160
      WHEN 'power'       THEN value BETWEEN 0 AND 80
    END
  )
)
AS SELECT
  reading_id,
  machine_id,
  sensor_type,
  unit,
  CAST(value AS DOUBLE)       AS value,
  CAST(event_ts AS TIMESTAMP) AS event_ts,
  gateway_id,
  _source_file,
  _ingested_at
FROM STREAM(${catalog_name}.${bronze_schema}.bronze_sensor_readings);

CREATE OR REFRESH STREAMING TABLE ${catalog_name}.${silver_schema}.silver_sensor_readings
COMMENT 'Typed IoT sensor readings, one row per machine, sensor and minute (deduplicated, latest batch wins). NULL values and unknown sensors are dropped; out-of-envelope values are kept and counted by the within_operating_range expectation.'
CLUSTER BY (machine_id, event_ts);

CREATE FLOW silver_sensor_readings_dedup AS AUTO CDC INTO ${catalog_name}.${silver_schema}.silver_sensor_readings
FROM STREAM(sensor_readings_typed)
KEYS (machine_id, sensor_type, event_ts)
SEQUENCE BY STRUCT(_ingested_at, _source_file)
STORED AS SCD TYPE 1;

-- Production counts -----------------------------------------------------------------
-- A job rerun re-sends windows that already landed. AUTO CDC (SCD Type 1) keeps one row per
-- (machine_id, window_start): the latest batch wins, so gold never sums a window twice.
CREATE TEMPORARY VIEW production_counts_typed (
  CONSTRAINT valid_window      EXPECT (window_start IS NOT NULL AND planned_sec > 0) ON VIOLATION DROP ROW,
  CONSTRAINT run_within_plan   EXPECT (run_sec BETWEEN 0 AND planned_sec)           ON VIOLATION DROP ROW,
  CONSTRAINT good_le_total     EXPECT (good_count BETWEEN 0 AND total_count)        ON VIOLATION DROP ROW,
  -- Warn only: a window with no output at all usually means a stopped machine or a PLC gap
  CONSTRAINT some_output       EXPECT (total_count > 0)
)
AS SELECT
  machine_id,
  CAST(window_start AS TIMESTAMP) AS window_start,
  CAST(planned_sec AS INT)        AS planned_sec,
  CAST(run_sec AS INT)            AS run_sec,
  CAST(total_count AS INT)        AS total_count,
  CAST(good_count AS INT)         AS good_count,
  _source_file,
  _ingested_at
FROM STREAM(${catalog_name}.${bronze_schema}.bronze_production_counts);

CREATE OR REFRESH STREAMING TABLE ${catalog_name}.${silver_schema}.silver_production_counts
COMMENT 'Typed PLC production counters, one row per machine and 15-minute window (deduplicated, latest batch wins): planned and run seconds, total and good parts. Inputs of availability, performance and quality (OEE).'
CLUSTER BY (machine_id, window_start);

-- Sequence: ingestion time, then the source file (batch_<yyyyMMdd_HHmmss>) to break ties when
-- two batches are ingested in the same update.
CREATE FLOW silver_production_counts_dedup AS AUTO CDC INTO ${catalog_name}.${silver_schema}.silver_production_counts
FROM STREAM(production_counts_typed)
KEYS (machine_id, window_start)
SEQUENCE BY STRUCT(_ingested_at, _source_file)
STORED AS SCD TYPE 1;

-- Maintenance work orders -----------------------------------------------------------
CREATE OR REFRESH STREAMING TABLE ${catalog_name}.${silver_schema}.silver_work_orders (
  CONSTRAINT valid_work_order_id EXPECT (work_order_id IS NOT NULL)                          ON VIOLATION DROP ROW,
  CONSTRAINT valid_type          EXPECT (work_order_type IN ('PREVENTIVE', 'CORRECTIVE'))   ON VIOLATION DROP ROW,
  CONSTRAINT valid_status        EXPECT (status IN ('OPEN', 'CLOSED'))                       ON VIOLATION DROP ROW,
  CONSTRAINT non_negative_downtime EXPECT (downtime_minutes >= 0)
)
COMMENT 'Typed CMMS maintenance work orders: type (PREVENTIVE / CORRECTIVE), task, open time, downtime minutes and status.'
AS SELECT
  work_order_id,
  machine_id,
  work_order_type,
  task,
  CAST(opened_at AS TIMESTAMP)    AS opened_at,
  CAST(downtime_minutes AS INT)   AS downtime_minutes,
  status,
  _source_file,
  _ingested_at
FROM STREAM(${catalog_name}.${bronze_schema}.bronze_work_orders);

-- Machines: SCD Type 2 dimension from the asset master ------------------------------
-- Every batch re-sends all 24 machines. updated_at changes every batch, so it is excluded from
-- history tracking: a new version is only opened when a real attribute changes
-- (for example the M-019 firmware upgrades). Current rows: __END_AT IS NULL.
CREATE TEMPORARY VIEW assets_typed (
  CONSTRAINT valid_machine EXPECT (machine_id IS NOT NULL AND ideal_cycle_time_sec > 0) ON VIOLATION DROP ROW
)
AS SELECT
  machine_id,
  plant_id,
  plant_name,
  line_id,
  machine_type,
  CAST(ideal_cycle_time_sec AS DOUBLE) AS ideal_cycle_time_sec,
  CAST(install_date AS DATE)           AS install_date,
  firmware_version,
  CAST(updated_at AS TIMESTAMP)        AS updated_at
FROM STREAM(${catalog_name}.${bronze_schema}.bronze_assets);

CREATE OR REFRESH STREAMING TABLE ${catalog_name}.${silver_schema}.silver_machines
COMMENT 'Machine dimension (SCD Type 2) from the asset master: plant, line, machine type, ideal cycle time, install date and firmware. Current version: __END_AT IS NULL.';

CREATE FLOW silver_machines_scd2 AS AUTO CDC INTO ${catalog_name}.${silver_schema}.silver_machines
FROM STREAM(assets_typed)
KEYS (machine_id)
SEQUENCE BY updated_at
STORED AS SCD TYPE 2
TRACK HISTORY ON * EXCEPT (updated_at);
