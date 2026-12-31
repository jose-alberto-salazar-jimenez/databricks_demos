-- =====================================================================================
-- Gold layer: business KPIs as materialized views (batch reads of the silver tables).
-- OEE = Availability x Performance x Quality
--   Availability = run time / planned time
--   Performance  = (total parts x ideal cycle time) / run time
--   Quality      = good parts / total parts
-- Machine attributes come from the current version of the SCD Type 2 dimension (__END_AT IS NULL).
-- Target schema: ${catalog_name}.${gold_schema} (<schema>_gold); reads ${catalog_name}.${silver_schema}.
-- =====================================================================================

-- OEE per machine and hour ----------------------------------------------------------
CREATE OR REFRESH MATERIALIZED VIEW ${catalog_name}.${gold_schema}.gold_machine_oee (
  machine_id   STRING    COMMENT 'Machine identifier (M-001..M-024).',
  plant_id     STRING    COMMENT 'Plant identifier (PLT-01..PLT-03), from the current machine version.',
  line_id      STRING    COMMENT 'Production line identifier (PLT-nn-Ln).',
  machine_type STRING    COMMENT 'Machine type: CNC_MILL, HYDRAULIC_PRESS, ROBOT_WELDER or INJECTION_MOLDER.',
  hour_start   TIMESTAMP COMMENT 'Start of the hour (UTC) the 15-minute PLC windows are rolled up to.',
  planned_sec  BIGINT    COMMENT 'Planned production time in the hour, seconds.',
  run_sec      BIGINT    COMMENT 'Actual run time in the hour, seconds (planned time minus downtime).',
  total_count  BIGINT    COMMENT 'Total parts produced in the hour.',
  good_count   BIGINT    COMMENT 'Good (first-pass) parts produced in the hour.',
  availability DOUBLE    COMMENT 'Availability = run_sec / planned_sec (0 to 1).',
  performance  DOUBLE    COMMENT 'Performance = total_count x ideal cycle time / run_sec (0 to 1).',
  quality      DOUBLE    COMMENT 'Quality = good_count / total_count (0 to 1).',
  oee          DOUBLE    COMMENT 'Overall Equipment Effectiveness = availability x performance x quality (0 to 1).'
)
COMMENT 'Hourly OEE per machine: availability, performance, quality and OEE (all between 0 and 1), with planned/run seconds and part counts.'
AS
WITH hourly AS (
  SELECT
    p.machine_id,
    m.plant_id,
    m.line_id,
    m.machine_type,
    date_trunc('HOUR', p.window_start)          AS hour_start,
    sum(p.planned_sec)                          AS planned_sec,
    sum(p.run_sec)                              AS run_sec,
    sum(p.total_count)                          AS total_count,
    sum(p.good_count)                           AS good_count,
    sum(p.total_count * m.ideal_cycle_time_sec) AS ideal_run_sec
  FROM ${catalog_name}.${silver_schema}.silver_production_counts p
  JOIN ${catalog_name}.${silver_schema}.silver_machines m
    ON p.machine_id = m.machine_id AND m.__END_AT IS NULL
  GROUP BY ALL
)
SELECT
  machine_id,
  plant_id,
  line_id,
  machine_type,
  hour_start,
  planned_sec,
  run_sec,
  total_count,
  good_count,
  round(try_divide(run_sec, planned_sec), 4)      AS availability,
  round(try_divide(ideal_run_sec, run_sec), 4)    AS performance,
  round(try_divide(good_count, total_count), 4)   AS quality,
  round(try_divide(run_sec, planned_sec) * try_divide(ideal_run_sec, run_sec) * try_divide(good_count, total_count), 4) AS oee
FROM hourly;

-- Sensor health per machine, sensor and hour ----------------------------------------
-- Baseline = median hourly average of the same machine type and sensor in the same hour.
-- A machine is flagged when its hourly average is more than 25% above that baseline.
CREATE OR REFRESH MATERIALIZED VIEW ${catalog_name}.${gold_schema}.gold_sensor_health (
  machine_id        STRING    COMMENT 'Machine identifier (M-001..M-024).',
  plant_id          STRING    COMMENT 'Plant identifier (PLT-01..PLT-03), from the current machine version.',
  line_id           STRING    COMMENT 'Production line identifier (PLT-nn-Ln).',
  machine_type      STRING    COMMENT 'Machine type; peers of the same type form the baseline.',
  sensor_type       STRING    COMMENT 'Sensor: temperature, vibration, pressure or power.',
  unit              STRING    COMMENT 'Unit of the sensor values: C, mm_s, bar or kW.',
  hour_start        TIMESTAMP COMMENT 'Start of the hour (UTC) of the readings.',
  readings          BIGINT    COMMENT 'Number of valid (non-NULL) readings in the hour.',
  avg_value         DOUBLE    COMMENT 'Average sensor value in the hour.',
  min_value         DOUBLE    COMMENT 'Minimum sensor value in the hour.',
  max_value         DOUBLE    COMMENT 'Maximum sensor value in the hour.',
  stddev_value      DOUBLE    COMMENT 'Sample standard deviation of the sensor values in the hour.',
  baseline_value    DOUBLE    COMMENT 'Peer baseline: median hourly average of the same machine type and sensor in the same hour.',
  ratio_to_baseline DOUBLE    COMMENT 'avg_value / baseline_value (1.0 = behaves like its peers).',
  is_anomaly        BOOLEAN   COMMENT 'TRUE when avg_value is more than 25% above baseline_value.'
)
COMMENT 'Hourly sensor statistics per machine and sensor (avg, min, max, stddev) with a peer baseline (median of the same machine type) and an anomaly flag (avg > 1.25 x baseline).'
AS
WITH hourly AS (
  SELECT
    r.machine_id,
    m.plant_id,
    m.line_id,
    m.machine_type,
    r.sensor_type,
    r.unit,
    date_trunc('HOUR', r.event_ts) AS hour_start,
    count(*)                       AS readings,
    avg(r.value)                   AS avg_value,
    min(r.value)                   AS min_value,
    max(r.value)                   AS max_value,
    stddev(r.value)                AS stddev_value
  FROM ${catalog_name}.${silver_schema}.silver_sensor_readings r
  JOIN ${catalog_name}.${silver_schema}.silver_machines m
    ON r.machine_id = m.machine_id AND m.__END_AT IS NULL
  GROUP BY ALL
), with_baseline AS (
  SELECT
    *,
    percentile_approx(avg_value, 0.5) OVER (PARTITION BY machine_type, sensor_type, hour_start) AS baseline_value
  FROM hourly
)
SELECT
  machine_id,
  plant_id,
  line_id,
  machine_type,
  sensor_type,
  unit,
  hour_start,
  readings,
  round(avg_value, 3)                         AS avg_value,
  round(min_value, 3)                         AS min_value,
  round(max_value, 3)                         AS max_value,
  round(stddev_value, 3)                      AS stddev_value,
  round(baseline_value, 3)                    AS baseline_value,
  round(try_divide(avg_value, baseline_value), 3) AS ratio_to_baseline,
  avg_value > 1.25 * baseline_value           AS is_anomaly
FROM with_baseline;

-- Maintenance per machine and day ---------------------------------------------------
CREATE OR REFRESH MATERIALIZED VIEW ${catalog_name}.${gold_schema}.gold_maintenance_summary (
  machine_id             STRING COMMENT 'Machine identifier the work orders belong to.',
  plant_id               STRING COMMENT 'Plant identifier, from the current machine version (NULL if the machine is unknown).',
  line_id                STRING COMMENT 'Production line identifier (NULL if the machine is unknown).',
  machine_type           STRING COMMENT 'Machine type (NULL if the machine is unknown).',
  work_date              DATE   COMMENT 'Date (UTC) the work orders were opened.',
  work_orders            BIGINT COMMENT 'Number of work orders opened that day.',
  corrective_work_orders BIGINT COMMENT 'Number of CORRECTIVE (breakdown) work orders.',
  preventive_work_orders BIGINT COMMENT 'Number of PREVENTIVE (planned) work orders.',
  open_work_orders       BIGINT COMMENT 'Number of work orders still OPEN.',
  total_downtime_minutes BIGINT COMMENT 'Total downtime reported on the work orders, minutes.',
  mttr_minutes           DOUBLE COMMENT 'Mean time to repair: average downtime of CLOSED CORRECTIVE work orders, minutes (NULL if none).'
)
COMMENT 'Daily maintenance summary per machine: work orders by type and status, total downtime minutes and MTTR (mean downtime of closed corrective work orders, minutes).'
AS SELECT
  w.machine_id,
  m.plant_id,
  m.line_id,
  m.machine_type,
  CAST(w.opened_at AS DATE)                                       AS work_date,
  count(*)                                                        AS work_orders,
  count_if(w.work_order_type = 'CORRECTIVE')                      AS corrective_work_orders,
  count_if(w.work_order_type = 'PREVENTIVE')                      AS preventive_work_orders,
  count_if(w.status = 'OPEN')                                     AS open_work_orders,
  sum(w.downtime_minutes)                                         AS total_downtime_minutes,
  round(avg(w.downtime_minutes) FILTER (WHERE w.work_order_type = 'CORRECTIVE' AND w.status = 'CLOSED'), 1) AS mttr_minutes
FROM ${catalog_name}.${silver_schema}.silver_work_orders w
LEFT JOIN ${catalog_name}.${silver_schema}.silver_machines m
  ON w.machine_id = m.machine_id AND m.__END_AT IS NULL
GROUP BY ALL;

-- Plant and line KPIs per day -------------------------------------------------------
CREATE OR REFRESH MATERIALIZED VIEW ${catalog_name}.${gold_schema}.gold_plant_daily_kpis (
  plant_id           STRING COMMENT 'Plant identifier (PLT-01..PLT-03).',
  plant_name         STRING COMMENT 'Plant name: Monterrey, Guadalajara or Queretaro.',
  line_id            STRING COMMENT 'Production line identifier (PLT-nn-Ln).',
  production_date    DATE   COMMENT 'Production date (UTC) of the 15-minute PLC windows.',
  machines_reporting BIGINT COMMENT 'Number of distinct machines with production counts that day.',
  total_count        BIGINT COMMENT 'Total parts produced.',
  good_count         BIGINT COMMENT 'Good (first-pass) parts produced.',
  scrap_count        BIGINT COMMENT 'Scrapped parts = total_count - good_count.',
  scrap_rate         DOUBLE COMMENT 'Scrap rate = scrap_count / total_count (0 to 1).',
  availability       DOUBLE COMMENT 'Availability = run time / planned time (0 to 1).',
  performance        DOUBLE COMMENT 'Performance = total parts x ideal cycle time / run time (0 to 1).',
  quality            DOUBLE COMMENT 'Quality = good_count / total_count (0 to 1).',
  oee                DOUBLE COMMENT 'Overall Equipment Effectiveness = availability x performance x quality (0 to 1).'
)
COMMENT 'Daily KPIs per plant and line: OEE and its components, total / good / scrap parts and scrap rate.'
AS
WITH daily AS (
  SELECT
    m.plant_id,
    m.plant_name,
    m.line_id,
    CAST(p.window_start AS DATE)                AS production_date,
    count(DISTINCT p.machine_id)                AS machines_reporting,
    sum(p.planned_sec)                          AS planned_sec,
    sum(p.run_sec)                              AS run_sec,
    sum(p.total_count)                          AS total_count,
    sum(p.good_count)                           AS good_count,
    sum(p.total_count * m.ideal_cycle_time_sec) AS ideal_run_sec
  FROM ${catalog_name}.${silver_schema}.silver_production_counts p
  JOIN ${catalog_name}.${silver_schema}.silver_machines m
    ON p.machine_id = m.machine_id AND m.__END_AT IS NULL
  GROUP BY ALL
)
SELECT
  plant_id,
  plant_name,
  line_id,
  production_date,
  machines_reporting,
  total_count,
  good_count,
  total_count - good_count                         AS scrap_count,
  round(try_divide(total_count - good_count, total_count), 4) AS scrap_rate,
  round(try_divide(run_sec, planned_sec), 4)       AS availability,
  round(try_divide(ideal_run_sec, run_sec), 4)     AS performance,
  round(try_divide(good_count, total_count), 4)    AS quality,
  round(try_divide(run_sec, planned_sec) * try_divide(ideal_run_sec, run_sec) * try_divide(good_count, total_count), 4) AS oee
FROM daily;
