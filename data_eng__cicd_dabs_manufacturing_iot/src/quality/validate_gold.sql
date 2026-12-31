-- =====================================================================================
-- Quality gate (SQL file task on a SQL warehouse), run by the job after the pipeline refresh.
-- Named parameters :catalog, :gold_schema and :silver_schema are job parameters (pushed down to the task).
-- Gold tables are read from the session schema (gold); silver tables with IDENTIFIER(:silver_schema || ...).
-- If any check fails, raise_error() fails the task, the job run, and therefore the CD workflow,
-- which stops a bad change before it reaches prod.
-- =====================================================================================

USE CATALOG IDENTIFIER(:catalog);
USE SCHEMA IDENTIFIER(:gold_schema);

CREATE OR REPLACE TEMPORARY VIEW quality_checks AS
SELECT 'gold_machine_oee has rows' AS check_name,
       (SELECT count(*) FROM gold_machine_oee) > 0 AS passed
UNION ALL
SELECT 'OEE and its components are between 0 and 1',
       (SELECT count_if(NOT (availability BETWEEN 0 AND 1 AND performance BETWEEN 0 AND 1
                             AND quality BETWEEN 0 AND 1 AND oee BETWEEN 0 AND 1))
        FROM gold_machine_oee) = 0
UNION ALL
SELECT 'gold_machine_oee is fresh (data in the last 3 hours)',
       (SELECT max(hour_start) FROM gold_machine_oee) >= current_timestamp() - INTERVAL 3 HOURS
UNION ALL
SELECT 'silver_machines has exactly 24 current machines',
       (SELECT count(*) FROM IDENTIFIER(:silver_schema || '.silver_machines') WHERE __END_AT IS NULL) = 24
       AND (SELECT count(DISTINCT machine_id) FROM IDENTIFIER(:silver_schema || '.silver_machines') WHERE __END_AT IS NULL) = 24
UNION ALL
SELECT 'no good_count > total_count in silver_production_counts',
       (SELECT count_if(good_count > total_count) FROM IDENTIFIER(:silver_schema || '.silver_production_counts')) = 0
UNION ALL
SELECT 'M-007 is flagged as a sensor anomaly',
       EXISTS (SELECT 1 FROM gold_sensor_health WHERE machine_id = 'M-007' AND is_anomaly)
UNION ALL
SELECT 'no machine other than M-007 is flagged',
       NOT EXISTS (SELECT 1 FROM gold_sensor_health WHERE machine_id <> 'M-007' AND is_anomaly)
UNION ALL
SELECT 'M-013 shows low availability (< 0.7)',
       (SELECT avg(availability) FROM gold_machine_oee WHERE machine_id = 'M-013') < 0.7
UNION ALL
SELECT 'gold_plant_daily_kpis covers 3 plants and 6 lines',
       (SELECT count(DISTINCT plant_id) = 3 AND count(DISTINCT line_id) = 6 FROM gold_plant_daily_kpis)
UNION ALL
SELECT 'gold_maintenance_summary has rows',
       (SELECT count(*) FROM gold_maintenance_summary) > 0;

-- Show every check (visible in the task output)
SELECT check_name, IF(coalesce(passed, false), 'PASS', 'FAIL') AS result FROM quality_checks;

-- Fail the task if any check failed (NULL counts as failed)
SELECT
  IF(count_if(NOT coalesce(passed, false)) > 0,
     raise_error(concat(CAST(count_if(NOT coalesce(passed, false)) AS STRING), ' gold quality check(s) failed: ',
                        array_join(collect_list(IF(coalesce(passed, false), NULL, check_name)), '; '))),
     concat('All ', CAST(count(*) AS STRING), ' gold quality checks passed')) AS quality_gate
FROM quality_checks;
