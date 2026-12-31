# Data dictionary: gold layer

The 4 gold materialized views of `src/pipeline/transformations/gold.sql`, in `<catalog>.<schema>_gold` (dev: `dabs_demo_dev.dev_<user>_manufacturing_iot_gold`, prod: `dabs_demo_prd.manufacturing_iot_gold`).
Table and column descriptions are the Unity Catalog comments, declared in the SQL; CI fails a pull request that adds a gold column without a type and comment (`test_gold_columns_have_comments`).
Extracted from `information_schema.columns` in dev on 2026-Dec-30: 52 of 52 columns have a comment. Row counts are from the same date, after 6 hourly batches; they grow by one batch per job run. All data is synthetic.

## `gold_machine_oee`

Hourly OEE per machine: availability, performance, quality and OEE (all between 0 and 1), with planned/run seconds and part counts. Grain: machine x hour. Rows in dev: 144 (24 machines x 6 hours).

| # | Column | Type | Description |
| --- | --- | --- | --- |
| 1 | `machine_id` | STRING | Machine identifier (M-001..M-024). |
| 2 | `plant_id` | STRING | Plant identifier (PLT-01..PLT-03), from the current machine version. |
| 3 | `line_id` | STRING | Production line identifier (PLT-nn-Ln). |
| 4 | `machine_type` | STRING | Machine type: CNC_MILL, HYDRAULIC_PRESS, ROBOT_WELDER or INJECTION_MOLDER. |
| 5 | `hour_start` | TIMESTAMP | Start of the hour (UTC) the 15-minute PLC windows are rolled up to. |
| 6 | `planned_sec` | BIGINT | Planned production time in the hour, seconds. |
| 7 | `run_sec` | BIGINT | Actual run time in the hour, seconds (planned time minus downtime). |
| 8 | `total_count` | BIGINT | Total parts produced in the hour. |
| 9 | `good_count` | BIGINT | Good (first-pass) parts produced in the hour. |
| 10 | `availability` | DOUBLE | Availability = run_sec / planned_sec (0 to 1). |
| 11 | `performance` | DOUBLE | Performance = total_count x ideal cycle time / run_sec (0 to 1). |
| 12 | `quality` | DOUBLE | Quality = good_count / total_count (0 to 1). |
| 13 | `oee` | DOUBLE | Overall Equipment Effectiveness = availability x performance x quality (0 to 1). |

## `gold_sensor_health`

Hourly sensor statistics per machine and sensor (avg, min, max, stddev) with a peer baseline (median of the same machine type) and an anomaly flag (avg > 1.25 x baseline). Grain: machine x sensor x hour. Rows in dev: 576 (24 machines x 4 sensors x 6 hours).

| # | Column | Type | Description |
| --- | --- | --- | --- |
| 1 | `machine_id` | STRING | Machine identifier (M-001..M-024). |
| 2 | `plant_id` | STRING | Plant identifier (PLT-01..PLT-03), from the current machine version. |
| 3 | `line_id` | STRING | Production line identifier (PLT-nn-Ln). |
| 4 | `machine_type` | STRING | Machine type; peers of the same type form the baseline. |
| 5 | `sensor_type` | STRING | Sensor: temperature, vibration, pressure or power. |
| 6 | `unit` | STRING | Unit of the sensor values: C, mm_s, bar or kW. |
| 7 | `hour_start` | TIMESTAMP | Start of the hour (UTC) of the readings. |
| 8 | `readings` | BIGINT | Number of valid (non-NULL) readings in the hour. |
| 9 | `avg_value` | DOUBLE | Average sensor value in the hour. |
| 10 | `min_value` | DOUBLE | Minimum sensor value in the hour. |
| 11 | `max_value` | DOUBLE | Maximum sensor value in the hour. |
| 12 | `stddev_value` | DOUBLE | Sample standard deviation of the sensor values in the hour. |
| 13 | `baseline_value` | DOUBLE | Peer baseline: median hourly average of the same machine type and sensor in the same hour. |
| 14 | `ratio_to_baseline` | DOUBLE | avg_value / baseline_value (1.0 = behaves like its peers). |
| 15 | `is_anomaly` | BOOLEAN | TRUE when avg_value is more than 25% above baseline_value. |

## `gold_maintenance_summary`

Daily maintenance summary per machine: work orders by type and status, total downtime minutes and MTTR (mean downtime of closed corrective work orders, minutes). Grain: machine x day, only machines with work orders. Rows in dev: 17.

| # | Column | Type | Description |
| --- | --- | --- | --- |
| 1 | `machine_id` | STRING | Machine identifier the work orders belong to. |
| 2 | `plant_id` | STRING | Plant identifier, from the current machine version (NULL if the machine is unknown). |
| 3 | `line_id` | STRING | Production line identifier (NULL if the machine is unknown). |
| 4 | `machine_type` | STRING | Machine type (NULL if the machine is unknown). |
| 5 | `work_date` | DATE | Date (UTC) the work orders were opened. |
| 6 | `work_orders` | BIGINT | Number of work orders opened that day. |
| 7 | `corrective_work_orders` | BIGINT | Number of CORRECTIVE (breakdown) work orders. |
| 8 | `preventive_work_orders` | BIGINT | Number of PREVENTIVE (planned) work orders. |
| 9 | `open_work_orders` | BIGINT | Number of work orders still OPEN. |
| 10 | `total_downtime_minutes` | BIGINT | Total downtime reported on the work orders, minutes. |
| 11 | `mttr_minutes` | DOUBLE | Mean time to repair: average downtime of CLOSED CORRECTIVE work orders, minutes (NULL if none). |

## `gold_plant_daily_kpis`

Daily KPIs per plant and line: OEE and its components, total / good / scrap parts and scrap rate. Grain: line x day. Rows in dev: 6 (6 lines x 1 day).

| # | Column | Type | Description |
| --- | --- | --- | --- |
| 1 | `plant_id` | STRING | Plant identifier (PLT-01..PLT-03). |
| 2 | `plant_name` | STRING | Plant name: Monterrey, Guadalajara or Queretaro. |
| 3 | `line_id` | STRING | Production line identifier (PLT-nn-Ln). |
| 4 | `production_date` | DATE | Production date (UTC) of the 15-minute PLC windows. |
| 5 | `machines_reporting` | BIGINT | Number of distinct machines with production counts that day. |
| 6 | `total_count` | BIGINT | Total parts produced. |
| 7 | `good_count` | BIGINT | Good (first-pass) parts produced. |
| 8 | `scrap_count` | BIGINT | Scrapped parts = total_count - good_count. |
| 9 | `scrap_rate` | DOUBLE | Scrap rate = scrap_count / total_count (0 to 1). |
| 10 | `availability` | DOUBLE | Availability = run time / planned time (0 to 1). |
| 11 | `performance` | DOUBLE | Performance = total parts x ideal cycle time / run time (0 to 1). |
| 12 | `quality` | DOUBLE | Quality = good_count / total_count (0 to 1). |
| 13 | `oee` | DOUBLE | Overall Equipment Effectiveness = availability x performance x quality (0 to 1). |

## Regenerate this page

```sql
SELECT table_name, ordinal_position + 1 AS position, column_name, data_type, comment
FROM dabs_demo_dev.information_schema.columns
WHERE table_schema = 'dev_josealberto_salazarjimenez_manufacturing_iot_gold'
  AND table_name NOT LIKE '\_\_%'           -- skip internal materialization tables
ORDER BY table_name, ordinal_position;
```
