# Query bank: validated SQL for the demo

Queries to show what the pipeline produced and to check a deployment by hand. Each one was run in dev on 2026-Dec-30 (serverless) after 6 hourly batches; the numbers below are from that run. Counts grow by one batch per job run, but the **pattern** column holds for any number of batches (the quality gate checks most of it automatically).

In dev, replace the prefix `dev_josealberto_salazarjimenez_` with your own (`databricks bundle summary --target dev`). In prod, use catalog `dabs_demo_prd` and schemas `manufacturing_iot`, `manufacturing_iot_bronze`, `manufacturing_iot_silver`, `manufacturing_iot_gold`.

```sql
USE CATALOG dabs_demo_dev;
USE SCHEMA dev_josealberto_salazarjimenez_manufacturing_iot_gold;
```

| # | Question | Pattern (any run) | Result on 2026-Dec-30 |
| --- | --- | --- | --- |
| 1 | Which machines are flagged as sensor anomalies? | Only M-007, temperature and vibration, about 1.6x its peers | M-007 temperature 6 hours (max 1.605x), vibration 6 hours (max 1.625x) |
| 2 | Which machines have the lowest OEE? | M-013 first, far below the rest, because of low availability | M-013 OEE 0.367 (availability 0.454); next M-019 0.797 |
| 3 | Which line has the lowest OEE? | PLT-02-L2 (M-013's line, Guadalajara) | PLT-02-L2 0.735; the other 5 lines 0.838-0.864 |
| 4 | How does SCD Type 2 track M-019's firmware? | One row per firmware change; only the current row has `__END_AT IS NULL` | 4 versions (v2.2, v2.0, v2.1, v2.0) |
| 5 | Is the machine dimension consistent? | 24 machines, 24 current rows, more versions than machines | 27 versions, 24 current, 24 machines |
| 6 | Which machines had the most maintenance downtime? | Varies (work orders are random) | M-006 305 min, M-015 206 min, M-004 189 min |
| 7 | How many rows did each layer keep? | Silver = bronze minus NULL values (dropped by `value_not_null`) | Bronze 34,560 sensor rows, 175 NULL; silver 34,385; `gold_machine_oee` 144 |
| 8 | What did the pipeline expectations do? | `value_not_null` drops the NULLs; `within_operating_range` only warns; production and work order expectations fail 0 | `value_not_null` 175 failed, `within_operating_range` 857 warned, all other silver expectations 0 failed |
| 9 | Is gold fresh? | Latest hour = hour of the last job run (the gate requires < 3 hours old) | 2026-12-30 21:00 UTC in both hourly tables |

## 1. Sensor anomalies

```sql
SELECT machine_id, sensor_type, count(*) AS anomaly_hours, round(max(ratio_to_baseline), 3) AS max_ratio
FROM gold_sensor_health
WHERE is_anomaly
GROUP BY ALL
ORDER BY machine_id, sensor_type;
```

| machine_id | sensor_type | anomaly_hours | max_ratio |
| --- | --- | --- | --- |
| M-007 | temperature | 6 | 1.605 |
| M-007 | vibration | 6 | 1.625 |

## 2. Lowest OEE machines

```sql
SELECT machine_id, line_id,
       round(avg(availability), 3) AS availability,
       round(avg(performance), 3)  AS performance,
       round(avg(quality), 3)      AS quality,
       round(avg(oee), 3)          AS oee
FROM gold_machine_oee
GROUP BY ALL
ORDER BY oee
LIMIT 5;
```

| machine_id | line_id | availability | performance | quality | oee |
| --- | --- | --- | --- | --- | --- |
| M-013 | PLT-02-L2 | 0.454 | 0.883 | 0.916 | 0.367 |
| M-019 | PLT-03-L1 | 0.967 | 0.875 | 0.940 | 0.797 |
| M-009 | PLT-02-L1 | 0.961 | 0.882 | 0.951 | 0.807 |
| M-012 | PLT-02-L1 | 0.958 | 0.886 | 0.955 | 0.811 |
| M-023 | PLT-03-L2 | 0.983 | 0.880 | 0.942 | 0.814 |

Ranks 2-5 change from run to run; M-013 stays first.

## 3. OEE by line

```sql
SELECT plant_name, line_id, round(avg(oee), 3) AS oee, round(avg(scrap_rate), 4) AS scrap_rate, sum(total_count) AS parts
FROM gold_plant_daily_kpis
GROUP BY ALL
ORDER BY oee;
```

| plant_name | line_id | oee | scrap_rate | parts |
| --- | --- | --- | --- | --- |
| Guadalajara | PLT-02-L2 | 0.735 | 0.0442 | 3,279 |
| Guadalajara | PLT-02-L1 | 0.838 | 0.0424 | 3,565 |
| Queretaro | PLT-03-L2 | 0.847 | 0.0392 | 3,622 |
| Queretaro | PLT-03-L1 | 0.855 | 0.0392 | 3,647 |
| Monterrey | PLT-01-L1 | 0.857 | 0.0388 | 3,657 |
| Monterrey | PLT-01-L2 | 0.864 | 0.0392 | 3,672 |

## 4. SCD Type 2 history of M-019

```sql
SELECT machine_id, firmware_version, __START_AT, __END_AT
FROM dev_josealberto_salazarjimenez_manufacturing_iot_silver.silver_machines
WHERE machine_id = 'M-019'
ORDER BY __START_AT;
```

| machine_id | firmware_version | __START_AT | __END_AT |
| --- | --- | --- | --- |
| M-019 | v2.2 | 2026-12-30 17:47:00 | 2026-12-30 18:27:00 |
| M-019 | v2.0 | 2026-12-30 18:27:00 | 2026-12-30 19:22:00 |
| M-019 | v2.1 | 2026-12-30 19:22:00 | 2026-12-30 21:27:00 |
| M-019 | v2.0 | 2026-12-30 21:27:00 | NULL |

The generator sets M-019's firmware to `v2.<hour % 3>`, so a new version appears only when the job runs in a different clock hour with a different firmware.

## 5. Machine dimension

```sql
SELECT count(*) AS versions, count_if(__END_AT IS NULL) AS current_rows, count(DISTINCT machine_id) AS machines
FROM dev_josealberto_salazarjimenez_manufacturing_iot_silver.silver_machines;
```

Result: 27 versions, 24 current rows, 24 machines.

## 6. Maintenance downtime

```sql
SELECT machine_id, sum(work_orders) AS work_orders, sum(corrective_work_orders) AS corrective,
       sum(total_downtime_minutes) AS downtime_min, round(avg(mttr_minutes), 1) AS mttr_min
FROM gold_maintenance_summary
GROUP BY ALL
ORDER BY downtime_min DESC
LIMIT 5;
```

| machine_id | work_orders | corrective | downtime_min | mttr_min |
| --- | --- | --- | --- | --- |
| M-006 | 4 | 1 | 305 | NULL |
| M-015 | 4 | 2 | 206 | 86.5 |
| M-004 | 3 | 1 | 189 | 39.0 |
| M-008 | 3 | 1 | 151 | NULL |
| M-017 | 2 | 1 | 151 | 66.0 |

`mttr_minutes` is NULL when the machine has no CLOSED corrective work order yet.

## 7. Rows per layer

```sql
SELECT 'bronze_sensor_readings' AS metric, count(*) AS n
FROM dev_josealberto_salazarjimenez_manufacturing_iot_bronze.bronze_sensor_readings
UNION ALL
SELECT 'bronze NULL values', count_if(value IS NULL)
FROM dev_josealberto_salazarjimenez_manufacturing_iot_bronze.bronze_sensor_readings
UNION ALL
SELECT 'silver_sensor_readings', count(*)
FROM dev_josealberto_salazarjimenez_manufacturing_iot_silver.silver_sensor_readings
UNION ALL
SELECT 'gold_machine_oee', count(*) FROM gold_machine_oee;
```

Result: bronze 34,560 (6 batches x 5,760), 175 NULL values, silver 34,385 (= 34,560 - 175), `gold_machine_oee` 144 (24 machines x 6 hours).

## 8. Pipeline expectations (event log)

The pipeline event log is a table in the bronze schema, the pipeline's default schema (`event_log_<pipeline id with underscores>`; find the name in the pipeline settings or Catalog Explorer).

```sql
SELECT x.dataset, x.name AS expectation, sum(x.passed_records) AS passed, sum(x.failed_records) AS failed
FROM (
  SELECT explode(from_json(details:flow_progress:data_quality:expectations,
           'array<struct<name:string,dataset:string,passed_records:bigint,failed_records:bigint>>')) AS x
  FROM dev_josealberto_salazarjimenez_manufacturing_iot_bronze.event_log_957d9a84_26a3_40b0_a351_c30cce857cea
  WHERE event_type = 'flow_progress'
    AND details:flow_progress:data_quality:expectations IS NOT NULL)
WHERE x.dataset LIKE '%\\_silver.%'          -- tables of the silver schema
   OR x.dataset IN ('sensor_readings_typed', 'production_counts_typed')  -- temporary views that feed the deduplicated silver tables
GROUP BY ALL
ORDER BY 1, 2;
```

| Table | Expectation | Passed | Failed |
| --- | --- | --- | --- |
| `silver_production_counts` | `good_le_total`, `run_within_plan`, `some_output`, `valid_window` | 576 each | 0 |
| `silver_sensor_readings` | `known_sensor`, `valid_event_ts`, `valid_machine_id` | 34,560 each | 0 |
| `silver_sensor_readings` | `value_not_null` (drop) | 34,385 | 175 |
| `silver_sensor_readings` | `within_operating_range` (warn) | 33,703 | 857 |
| `silver_work_orders` | `non_negative_downtime`, `valid_status`, `valid_type`, `valid_work_order_id` | 30 each | 0 |

Since silver deduplicates with AUTO CDC, the sensor and production expectations run on the temporary views `sensor_readings_typed` and `production_counts_typed`, and new events report them under those names (on 2026-Dec-31, after 9 batches: `sensor_readings_typed` 51,840 records, `value_not_null` 272 failed, `within_operating_range` 1,291 warned). For production, the new flow started by re-reading all of bronze, so after the two runs of 2026-Dec-30 22:38 and 22:40 UTC it reports 768 records passed (576 + 2 x 96), 0 failed. The 175 failed `value_not_null` records match the 175 NULL values in bronze (query 7). These figures come from the old event log in the base schema; moving the event log into bronze (and the full refresh that followed) started a new event log, so after the move the counts start again from the batches landed since then.

## 9. Freshness

```sql
SELECT 'gold_machine_oee' AS table_name, max(hour_start) AS latest FROM gold_machine_oee
UNION ALL
SELECT 'gold_sensor_health', max(hour_start) FROM gold_sensor_health;
```

Result: 2026-12-30 21:00 UTC for both.
