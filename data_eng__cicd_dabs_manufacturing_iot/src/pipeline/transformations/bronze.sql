-- =====================================================================================
-- Bronze layer: incremental Auto Loader ingestion (STREAM read_files) from the UC volume.
-- ${landing_path} comes from the pipeline configuration in resources/manufacturing_iot.pipeline.yml
-- (/Volumes/<catalog>/<schema>/landing). Raw columns are kept as delivered, plus lineage columns.
-- Target schema: ${catalog_name}.${bronze_schema} (<schema>_bronze).
-- =====================================================================================

-- IoT gateways: one JSON record per machine x sensor x minute
CREATE OR REFRESH STREAMING TABLE ${catalog_name}.${bronze_schema}.bronze_sensor_readings
COMMENT 'Raw IoT gateway telemetry (JSON) as landed, one row per machine, sensor and minute, plus lineage columns.'
AS SELECT
  *,
  _metadata.file_path AS _source_file,
  current_timestamp() AS _ingested_at
FROM STREAM read_files(
  '${landing_path}/sensor_readings/',
  format => 'json',
  schemaHints => 'reading_id STRING, machine_id STRING, sensor_type STRING, unit STRING, value DOUBLE, event_ts STRING, gateway_id STRING'
);

-- PLC counters: one JSON record per machine x 15-minute window
CREATE OR REFRESH STREAMING TABLE ${catalog_name}.${bronze_schema}.bronze_production_counts
COMMENT 'Raw PLC production counters (JSON) as landed, one row per machine and 15-minute window, plus lineage columns.'
AS SELECT
  *,
  _metadata.file_path AS _source_file,
  current_timestamp() AS _ingested_at
FROM STREAM read_files(
  '${landing_path}/production_counts/',
  format => 'json',
  schemaHints => 'machine_id STRING, window_start STRING, planned_sec INT, run_sec INT, total_count INT, good_count INT'
);

-- CMMS work orders (CSV)
CREATE OR REFRESH STREAMING TABLE ${catalog_name}.${bronze_schema}.bronze_work_orders
COMMENT 'Raw maintenance work orders from the CMMS (CSV) as landed, plus lineage columns.'
AS SELECT
  *,
  _metadata.file_path AS _source_file,
  current_timestamp() AS _ingested_at
FROM STREAM read_files(
  '${landing_path}/work_orders/',
  format => 'csv',
  header => true,
  schemaHints => 'work_order_id STRING, machine_id STRING, work_order_type STRING, task STRING, opened_at STRING, downtime_minutes INT, status STRING'
);

-- Asset master snapshot from the CMMS / MES (CSV), re-sent every batch
CREATE OR REFRESH STREAMING TABLE ${catalog_name}.${bronze_schema}.bronze_assets
COMMENT 'Raw asset master records (CSV), one row per machine per batch, plus lineage columns. Source of the SCD Type 2 silver_machines.'
AS SELECT
  *,
  _metadata.file_path AS _source_file,
  current_timestamp() AS _ingested_at
FROM STREAM read_files(
  '${landing_path}/assets/',
  format => 'csv',
  header => true,
  schemaHints => 'machine_id STRING, plant_id STRING, plant_name STRING, line_id STRING, machine_type STRING, ideal_cycle_time_sec DOUBLE, install_date STRING, firmware_version STRING, updated_at STRING'
);
