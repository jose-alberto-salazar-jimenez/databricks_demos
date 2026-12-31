-- Databricks notebook source
-- MAGIC %md
-- MAGIC # Generate simulated manufacturing IoT source data (SQL only)
-- MAGIC
-- MAGIC Lands **one batch per run** into the UC volume `/Volumes/<catalog>/<schema>/<volume>/<source>/batch_<batch_id>/`,
-- MAGIC so earlier batches are never overwritten and Auto Loader (`read_files`) picks up only the new files.
-- MAGIC
-- MAGIC | Source | System it simulates | Format | Rows per batch |
-- MAGIC | --- | --- | --- | --- |
-- MAGIC | `assets/` | Asset master (CMMS / MES) | CSV | 24 |
-- MAGIC | `sensor_readings/` | IoT gateways (1 reading per machine x sensor x minute, last 60 min) | JSON | 5,760 |
-- MAGIC | `production_counts/` | PLC counters (per machine x 15-minute window, last hour) | JSON | 96 |
-- MAGIC | `work_orders/` | Maintenance work orders (CMMS) | CSV | 5 |
-- MAGIC
-- MAGIC Built-in "stories" for the demo: **M-007** (a robot welder) runs hot (temperature and vibration x1.6),
-- MAGIC **M-013** loses 300-600 s per 15-minute window (low availability), about 0.5% of sensor values are NULL,
-- MAGIC and **M-019** changes firmware version during the day (SCD Type 2 history in `silver_machines`).
-- MAGIC
-- MAGIC Parameters (job parameters or notebook widgets): `catalog`, `schema`, `volume`.
-- MAGIC Files are written with `EXECUTE IMMEDIATE` + `INSERT OVERWRITE DIRECTORY`. The statement text is built with
-- MAGIC double-quoted strings and `||`: doubled single quotes (`''`) do not escape a quote inside a Spark SQL literal.

-- COMMAND ----------

-- Batch context: landing path, batch id and the end of the simulated hour
DECLARE OR REPLACE VARIABLE landing STRING;
DECLARE OR REPLACE VARIABLE batch_id STRING;
DECLARE OR REPLACE VARIABLE batch_end TIMESTAMP;

SET VAR landing = '/Volumes/' || :catalog || '/' || :schema || '/' || :volume;
SET VAR batch_id = date_format(current_timestamp(), 'yyyyMMdd_HHmmss');
SET VAR batch_end = date_trunc('MINUTE', current_timestamp());

SELECT landing, batch_id, batch_end;

-- COMMAND ----------

-- (a) Asset master: 24 machines, 3 plants x 2 lines x 4 machine types
CREATE OR REPLACE TEMPORARY VIEW machines AS
SELECT
  format_string('M-%03d', id + 1) AS machine_id,
  format_string('PLT-%02d', CAST(floor(id / 8) AS INT) + 1) AS plant_id,
  element_at(array('Monterrey', 'Guadalajara', 'Queretaro'), CAST(floor(id / 8) AS INT) + 1) AS plant_name,
  format_string('PLT-%02d-L%d', CAST(floor(id / 8) AS INT) + 1, CAST(floor((id % 8) / 4) AS INT) + 1) AS line_id,
  element_at(array('CNC_MILL', 'HYDRAULIC_PRESS', 'ROBOT_WELDER', 'INJECTION_MOLDER'), CAST(id % 4 AS INT) + 1) AS machine_type,
  element_at(array(30.0D, 12.0D, 45.0D, 20.0D), CAST(id % 4 AS INT) + 1) AS ideal_cycle_time_sec,
  CAST(DATE'2019-01-01' + CAST(id * 53 AS INT) AS STRING) AS install_date,
  -- M-019 cycles through firmware versions by hour -> new SCD Type 2 versions downstream
  IF(id = 18, concat('v2.', CAST(hour(batch_end) % 3 AS STRING)), 'v2.0') AS firmware_version,
  date_format(batch_end, 'yyyy-MM-dd HH:mm:ss') AS updated_at
FROM range(24);

-- COMMAND ----------

-- (b) Sensor telemetry: 24 machines x 4 sensors x 60 minutes, hash-based (reproducible per batch) noise
CREATE OR REPLACE TEMPORARY VIEW sensor_readings AS
WITH base AS (
  SELECT m.machine_id, s.sensor_type, s.unit, s.base_value, s.noise,
         batch_end - make_interval(0, 0, 0, 0, 0, CAST(t.id + 1 AS INT), 0) AS event_ts
  FROM machines m
  CROSS JOIN (VALUES
    ('temperature', 'C',    65.0D,  4.0D),
    ('vibration',   'mm_s',  3.5D,  0.8D),
    ('pressure',    'bar', 120.0D,  6.0D),
    ('power',       'kW',   42.0D,  5.0D)) AS s(sensor_type, unit, base_value, noise)
  CROSS JOIN range(60) t
), vals AS (
  SELECT *, (abs(hash(machine_id, sensor_type, event_ts, batch_id)) % 10000) / 10000.0D AS r FROM base
)
SELECT
  uuid() AS reading_id,
  machine_id,
  sensor_type,
  unit,
  CASE
    WHEN r < 0.005 THEN NULL                                                     -- ~0.5% dropped values
    WHEN machine_id = 'M-007' AND sensor_type IN ('temperature', 'vibration')
      THEN round(base_value * 1.6D + (r - 0.5D) * 2 * noise, 3)                  -- M-007 runs hot
    ELSE round(base_value + (r - 0.5D) * 2 * noise, 3)
  END AS value,
  date_format(event_ts, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS event_ts,
  concat('GW-', substr(machine_id, 3, 3)) AS gateway_id
FROM vals;

-- COMMAND ----------

-- (c) PLC production counts: per machine x 15-minute window over the last hour
--     PLCs report fixed quarter-hour windows (:00, :15, :30, :45): the last 4 complete windows before
--     batch_end. A rerun in the same quarter hour re-sends the same (machine_id, window_start) keys,
--     which silver deduplicates (AUTO CDC, latest batch wins).
CREATE OR REPLACE TEMPORARY VIEW production_counts AS
WITH w AS (
  SELECT m.machine_id, m.ideal_cycle_time_sec,
         timestampadd(MINUTE, -(minute(batch_end) % 15) - (q.id + 1) * 15, batch_end) AS window_start,
         (abs(hash(m.machine_id, q.id, batch_id)) % 10000) / 10000.0D AS r
  FROM machines m CROSS JOIN range(4) q
), k AS (
  SELECT *,
    900 AS planned_sec,
    CAST(900 - CASE WHEN machine_id = 'M-013' THEN 300 + r * 300   -- chronic downtime
                    WHEN r < 0.15 THEN r * 1200                     -- occasional short stops
                    ELSE 0 END AS INT) AS run_sec,
    0.85D + r * 0.13D AS perf,
    0.95D + r * 0.045D AS qual
  FROM w
)
SELECT
  machine_id,
  date_format(window_start, "yyyy-MM-dd'T'HH:mm:ss'Z'") AS window_start,
  planned_sec,
  run_sec,
  CAST(floor(run_sec / ideal_cycle_time_sec * perf) AS INT) AS total_count,
  CAST(floor(floor(run_sec / ideal_cycle_time_sec * perf) * qual) AS INT) AS good_count
FROM k;

-- COMMAND ----------

-- (d) CMMS work orders: 5 per batch, opened during the last hour
CREATE OR REPLACE TEMPORARY VIEW work_orders AS
SELECT
  concat('WO-', batch_id, '-', lpad(CAST(id AS STRING), 2, '0')) AS work_order_id,
  format_string('M-%03d', CAST(abs(hash(id, batch_id)) % 24 AS INT) + 1) AS machine_id,
  IF(id % 3 = 0, 'CORRECTIVE', 'PREVENTIVE') AS work_order_type,
  element_at(array('BEARING_REPLACEMENT', 'LUBRICATION', 'SENSOR_CALIBRATION', 'HYDRAULIC_LEAK', 'SPINDLE_INSPECTION'),
             CAST(abs(hash(batch_id, id)) % 5 AS INT) + 1) AS task,
  date_format(batch_end - INTERVAL 1 HOUR + make_interval(0, 0, 0, 0, 0, CAST(id * 10 AS INT), 0), 'yyyy-MM-dd HH:mm:ss') AS opened_at,
  CAST(15 + abs(hash(id, 'dt', batch_id)) % 90 AS INT) AS downtime_minutes,
  IF(id = 0, 'OPEN', 'CLOSED') AS status
FROM range(5);

-- COMMAND ----------

-- Land the batch: one folder per source and batch (INSERT OVERWRITE only touches this new folder)
EXECUTE IMMEDIATE "INSERT OVERWRITE DIRECTORY '" || landing || "/assets/batch_" || batch_id || "' USING CSV OPTIONS (header 'true') SELECT * FROM machines";
EXECUTE IMMEDIATE "INSERT OVERWRITE DIRECTORY '" || landing || "/sensor_readings/batch_" || batch_id || "' USING JSON SELECT * FROM sensor_readings";
EXECUTE IMMEDIATE "INSERT OVERWRITE DIRECTORY '" || landing || "/production_counts/batch_" || batch_id || "' USING JSON SELECT * FROM production_counts";
EXECUTE IMMEDIATE "INSERT OVERWRITE DIRECTORY '" || landing || "/work_orders/batch_" || batch_id || "' USING CSV OPTIONS (header 'true') SELECT * FROM work_orders";

-- COMMAND ----------

-- Batch summary (read back from the landed files of this batch)
SELECT 'assets' AS source, count(*) AS rows_landed FROM read_files(landing || '/assets/batch_' || batch_id, format => 'csv', header => true)
UNION ALL SELECT 'sensor_readings', count(*) FROM read_files(landing || '/sensor_readings/batch_' || batch_id, format => 'json')
UNION ALL SELECT 'production_counts', count(*) FROM read_files(landing || '/production_counts/batch_' || batch_id, format => 'json')
UNION ALL SELECT 'work_orders', count(*) FROM read_files(landing || '/work_orders/batch_' || batch_id, format => 'csv', header => true);
