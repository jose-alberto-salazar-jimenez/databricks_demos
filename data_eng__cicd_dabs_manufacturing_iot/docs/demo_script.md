# Demo script (15 minutes): Manufacturing IoT CI/CD with Declarative Automation Bundles

Companion to the [README](../README.md), which covers the story, architecture, objects, deployment and validation results. Expected query results are in [query_bank.md](query_bank.md) and column definitions in [data_dictionary.md](data_dictionary.md). Each act has a **Say** cue (the message) and a **Show** cue (what is on screen).

## Environments

| Target | Workspace | Catalog | Mode | Deployed by | Job schedule |
| --- | --- | --- | --- | --- | --- |
| `dev` | `https://dbc-e966d4c9-969b.cloud.databricks.com/` | `dabs_demo_dev` | development (prefixed names, schedule paused) | you (laptop) or CD with the dev service principal | paused |
| `prod` | `https://dbc-992e1b3e-7b1e.cloud.databricks.com/` | `dabs_demo_prd` | production (runs as the prod service principal) | CD only, after the dev run passes | hourly (`0 0 * * * ?`, UTC) |

## Names used below

In dev, development mode prefixes every schema with `dev_<user>_`. The examples use the user `josealberto.salazarjimenez@databricks.com`; replace `dev_josealberto_salazarjimenez_` with your own prefix (shown by `databricks bundle summary --target dev`). When CD deploys dev with the service principal, the prefix is the service principal's name instead.

| What | Dev name |
| --- | --- |
| Catalog | `dabs_demo_dev` |
| Base schema (landing volume, pipeline event log) | `dev_josealberto_salazarjimenez_manufacturing_iot` |
| Layer schemas | `dev_josealberto_salazarjimenez_manufacturing_iot_bronze`, `..._silver`, `..._gold` |
| Landing volume | `/Volumes/dabs_demo_dev/dev_josealberto_salazarjimenez_manufacturing_iot/landing` |
| Job / pipeline | `[dev josealberto_salazarjimenez] data_eng__cicd_dabs_manufacturing_iot_job` / `..._pipeline` |

## Before the demo (prep, about 10 minutes)

### 0. Point the demo at this session's workspaces

Demo workspaces are temporary: when you get a new dev / prod pair, their URLs (and usually the service principals) change. `databricks.yml` holds the values in use, and `scripts/refresh_environments.py` replaces them in `databricks.yml`, the README and every doc in one pass:

```bash
cd data_eng__cicd_dabs_manufacturing_iot
python scripts/refresh_environments.py              # shows the current values and the files that contain them
python scripts/refresh_environments.py \
  --dev-host https://<new-dev>.cloud.databricks.com/ --prod-host https://<new-prod>.cloud.databricks.com/ \
  --dev-sp <dev application id> --prod-sp <prod application id>   # pass only what changed
```

Other options: `--dev-catalog`, `--prod-catalog`, `--warehouse`. The script then prints what it cannot change from the repository: the GitHub `dev` / `prod` environment secrets (`DATABRICKS_HOST`, `DATABRICKS_CLIENT_ID`, `DATABRICKS_CLIENT_SECRET`), the catalog and warehouse grants for the new service principals, and the CLI login. The `test_docs_match_bundle_environments` test fails CI if any doc still shows a workspace URL or service principal ID that is not in `databricks.yml`. Commit and push the changed files before the demo.

### 1. Deploy and run dev

Run from a terminal with the Databricks CLI, in the repository checkout:

```bash
databricks auth login --host https://dbc-e966d4c9-969b.cloud.databricks.com/   # once per machine
cd data_eng__cicd_dabs_manufacturing_iot
pip install pytest pyyaml && pytest -q                     # offline checks: 23 passed
databricks bundle validate --strict --target dev
databricks bundle deploy --target dev
databricks bundle run manufacturing_iot_job --target dev  # about 2 minutes: generate -> pipeline -> quality gate
databricks bundle summary --target dev                     # links to the job, pipeline, schemas and volume
```

* Run the job a second time in a **later clock hour**: M-019 changes firmware by hour, so a second run in another hour gives `silver_machines` a second SCD Type 2 version to show in step 4.
* Open these tabs in advance: `databricks.yml` and `resources/` in your editor, the pipeline graph and the last job run (links from `bundle summary`), a SQL editor with the queries of steps 4 and 5, and the GitHub repository (Pull requests and Actions tabs).
* For step 6, make sure the GitHub setup in [github_setup.md](github_setup.md) is done (service principals, `dev` / `prod` environments with secrets, the `protect-main` ruleset) and that `main` is green.

### Checklist (5 minutes before)

- [ ] `python scripts/refresh_environments.py` lists this session's workspace URLs and service principals, and the GitHub environment secrets match them.
- [ ] `databricks current-user me` works for the dev workspace (CLI auth not expired).
- [ ] `pytest -q` shows 23 passed and `bundle validate --strict --target dev` shows "Validation OK!".
- [ ] The last dev job run is green and its `validate_gold` output says "All 10 gold quality checks passed".
- [ ] Baseline values match [query_bank.md](query_bank.md): only M-007 flagged, M-013 lowest OEE, PLT-02-L2 lowest line.
- [ ] `main` is green in GitHub Actions, and no demo branch from the last session is left open.
- [ ] The `prod` environment has a required reviewer (you), so the approval step is visible; prod has data from an earlier CD run.
- [ ] Tabs open: editor with `databricks.yml` and `resources/`, pipeline graph, last job run, SQL editor with the query bank, GitHub Pull requests and Actions.

## Script

### 1. Story (2 min)

**Say:** "Four plant systems land data every hour; the plant manager wants OEE and early warnings, and the data team wants every change tested and promoted automatically." **Show:** the README architecture diagram.

* 24 machines in 3 plants (Monterrey, Guadalajara, Queretaro), 2 lines per plant. Four source systems: IoT gateways (sensor readings every minute), PLCs (counts every 15 minutes), CMMS (work orders), asset master.
* The three asks of the plant manager: OEE per machine / line / plant, early warning of machines drifting from their peers, maintenance KPIs (downtime, MTTR).
* The ask of the data team: every change goes through a pull request, is tested, runs end to end in dev, and only then reaches prod. No manual clicks.

### 2. The bundle (3 min)

**Say:** "Everything you will see (schemas, volume, pipeline, job, permissions) is YAML in Git next to the SQL. Dev and prod differ only by target values." **Show:** `databricks.yml`, then `resources/`.

Open the files and point out:

| File | What to show |
| --- | --- |
| `databricks.yml` | Variables `catalog`, `schema`, `warehouse_id`, `job_schedule_cron`. Target `dev` (`mode: development`: name prefixes, paused schedule, `sync_mode: overwrite`) vs `prod` (`mode: production`, own `root_path`, catalog `dabs_demo_prd`, permissions) |
| `resources/*.schema.yml` | 4 schemas, one per file: base (landing, event log) and one per layer, `${var.schema}_bronze` / `_silver` / `_gold` |
| `resources/landing.volume.yml` | Managed volume that receives the source files |
| `resources/manufacturing_iot.pipeline.yml` | Serverless pipeline, glob over `src/pipeline/transformations/**`, configuration `landing_path`, `catalog_name`, `bronze_schema`, `silver_schema`, `gold_schema` (resolved per target with `${resources.schemas.<key>.name}`) |
| `resources/manufacturing_iot.job.yml` | 3 tasks (`generate_source_data` -> `refresh_pipeline` -> `validate_gold`), job parameters, hourly cron |

Show how one definition resolves differently per target:

```bash
databricks bundle summary --target dev                           # deployed names and URLs in dev
databricks bundle validate --target dev --output json > dev.json # full resolved config: look at resources.schemas and resources.pipelines.*.configuration
```

Key message: prod differs only by target values (host, catalog, warehouse, permissions); the code is the same.

### 3. Generator (2 min)

**Say:** "A SQL notebook simulates the four source systems, with three stories built in so there is always something to find." **Show:** `generate_sources.sql` and the landing volume.

Open `src/data_generator/generate_sources.sql` (a SQL notebook in the deployed bundle):

* Parameters `:catalog`, `:schema`, `:volume` come from the job parameters.
* The built-in stories: M-007 runs hot (`base_value * 1.6D` for temperature and vibration), M-013 loses 300-600 s per window (`run_sec`), M-019 firmware `v2.<hour % 3>`, about 0.5% NULL readings (`r < 0.005`).
* One folder per source and batch, written with `EXECUTE IMMEDIATE` + `INSERT OVERWRITE DIRECTORY`, so new batches never overwrite old ones.

Show the landed batches:

```bash
databricks fs ls dbfs:/Volumes/dabs_demo_dev/dev_josealberto_salazarjimenez_manufacturing_iot/landing/sensor_readings/
```

Or in Catalog Explorer: `dabs_demo_dev` > base schema > Volumes > `landing`.

### 4. Pipeline (3 min)

**Say:** "One serverless pipeline, in SQL, ingests incrementally, enforces data quality with expectations, tracks machine history with SCD Type 2 and publishes gold KPIs, each layer in its own schema." **Show:** the pipeline graph, then the data quality tab of `silver_sensor_readings`.

Open the pipeline from the `bundle summary` link:

* **Graph**: bronze -> silver -> gold, one pipeline publishing to three schemas. Open `bronze.sql`, `silver.sql` and `gold.sql` and show the qualified targets, for example `${catalog_name}.${silver_schema}.silver_sensor_readings` and `STREAM(${catalog_name}.${bronze_schema}.bronze_sensor_readings)`.
* **Data quality**: select `silver_sensor_readings`: `value_not_null` drops about 0.5% of rows (5,760 in, about 5,730 out per batch); `within_operating_range` warns on M-007's temperature. Select `silver_production_counts`: `good_le_total` and `run_within_plan` drop nothing on good data.
* **SCD Type 2** (`AUTO CDC ... STORED AS SCD TYPE 2`, history on every column except `updated_at`):

```sql
SELECT machine_id, firmware_version, __START_AT, __END_AT
FROM dabs_demo_dev.dev_josealberto_salazarjimenez_manufacturing_iot_silver.silver_machines
WHERE machine_id = 'M-019'
ORDER BY __START_AT;
-- one row per firmware version; the current one has __END_AT IS NULL
```

### 5. Insights (2 min)

**Say:** "The gold tables answer the plant manager directly: M-007 runs hot, M-013 loses availability, and line PLT-02-L2 pays for it." **Show:** queries 1-3 of [query_bank.md](query_bank.md).

```sql
USE CATALOG dabs_demo_dev;
USE SCHEMA dev_josealberto_salazarjimenez_manufacturing_iot_gold;

-- Early warning: only M-007 (temperature and vibration about 1.6x its peers)
SELECT machine_id, sensor_type, hour_start, avg_value, baseline_value, ratio_to_baseline
FROM gold_sensor_health
WHERE is_anomaly
ORDER BY hour_start DESC, ratio_to_baseline DESC;

-- Lowest OEE: M-013 first (low availability), far below the rest
SELECT machine_id, line_id,
       round(avg(availability), 3) AS availability,
       round(avg(performance), 3)  AS performance,
       round(avg(quality), 3)      AS quality,
       round(avg(oee), 3)          AS oee
FROM gold_machine_oee
GROUP BY ALL
ORDER BY oee
LIMIT 5;

-- Line view: PLT-02-L2 (M-013's line) has the lowest daily OEE
SELECT plant_name, line_id, production_date, oee, scrap_rate
FROM gold_plant_daily_kpis
ORDER BY oee;
```

Open the table in Catalog Explorer to show that every gold column has a comment (enforced by `test_gold_columns_have_comments` in CI).

### 6. CI/CD (3 min)

**Say:** "Now we break the logic on purpose. CI says the change is valid, but the quality gate in the dev run stops it before prod." **Show:** the PR checks, then the failed dev job run in GitHub Actions and in Databricks.

Two gates: **CI** on the pull request (pytest + `bundle validate`) catches broken configuration; the **quality gate** in the CD dev run catches broken logic, before prod.

**Main path: bad logic is stopped before prod.** Raise the anomaly threshold so M-007 is no longer flagged:

```bash
git checkout main && git pull
git checkout -b demo/anomaly-threshold
# src/pipeline/transformations/gold.sql, in gold_sensor_health:
#   avg_value > 1.25 * baseline_value           AS is_anomaly
# becomes
#   avg_value > 2.0 * baseline_value            AS is_anomaly
git commit -am "Raise sensor anomaly threshold to 2x baseline"
git push -u origin demo/anomaly-threshold
gh pr create --base main --fill        # or open the PR in the GitHub UI
```

1. On the PR, CI runs **Unit tests** and **Validate bundle (dev)**: both green, because the configuration is valid.
2. Merge it (`gh pr merge --squash`). CD runs **Unit tests** -> **Deploy and run (dev)**: the job fails at `validate_gold` with `1 gold quality check(s) failed: M-007 is flagged as a sensor anomaly` (M-007 peaks at about 1.6x, below the new 2.0x). **Deploy (prod)** is skipped, so prod keeps the old, correct logic.
3. Show the failure in the dev job run: the `validate_gold` task output lists PASS / FAIL per check.

Why change `gold.sql` and not the generator: the gold materialized view recomputes every hour of history, so the new rule hides M-007 everywhere. Changing the generator factor (`1.6D` to `1.0D`) only affects new batches; the check still passes while an older batch flags M-007, so that variant fails only on a fresh dev deployment.

**Green path: revert through a pull request** (the `protect-main` ruleset blocks direct pushes):

```bash
git checkout main && git pull
git checkout -b demo/revert-anomaly-threshold
git revert --no-edit HEAD              # HEAD = the squash-merged threshold change
git push -u origin demo/revert-anomaly-threshold
gh pr create --base main --fill && gh pr merge --squash
```

CD runs again: the dev job passes all 10 checks, and **Deploy (prod)** runs (after approval, if the `prod` environment has required reviewers): it deploys prod and runs the job once there.

**Optional, if time allows: CI blocks a broken PR.** Two typos, each caught by a different CI check:

| Change in `resources/manufacturing_iot.job.yml` | Caught by | Message |
| --- | --- | --- |
| `${var.catalog}` becomes `${var.catlog}` | **Validate bundle (dev)** | `Error: reference does not exist: ${var.catlog}` ... `did you mean: ${var.catalog}` |
| `${resources.pipelines.manufacturing_iot_pipeline.id}` becomes `..._pipline.id` | **Unit tests** (`bundle validate` accepts it) | `FAILED tests/test_bundle_config.py::test_job_task_graph` |

The `protect-main` ruleset blocks the merge until the check is green.

**Optional: a real feature change** (validated in dev on 2026-Dec-30). On a branch, add two KPIs and one check, and change the prod schedule:

* `gold.sql`, `gold_machine_oee`: add `scrap_count BIGINT COMMENT 'Scrap parts in the hour = total_count - good_count.'` and `downtime_sec BIGINT COMMENT 'Downtime in the hour, seconds = planned_sec - run_sec.'` to the column list (after `good_count`), and `total_count - good_count AS scrap_count` and `planned_sec - run_sec AS downtime_sec` to the SELECT.
* `validate_gold.sql`: add the check `'scrap_count and downtime_sec match the part counts and times'` (`count_if(scrap_count <> total_count - good_count OR scrap_count < 0 OR downtime_sec NOT BETWEEN 0 AND planned_sec) = 0`).
* `databricks.yml`, prod target: `job_schedule_cron: "0 0 6-22 * * ?"` (hourly during shifts only).

Expected in dev: "All 11 gold quality checks passed"; M-013 has by far the most downtime (9,595 s against 545 s for the next machine, with 6 hours of data in dev).

**Fallback without GitHub**: make the same `gold.sql` change locally and run `databricks bundle deploy --target dev` and `databricks bundle run manufacturing_iot_job --target dev`; the command exits with the same quality gate error. Undo the change and run both commands again to get back to green.

## Short path (8 minutes)

Act 1 (1 min), act 2 (2 min), query 1 of the query bank instead of acts 3-5 (1 min), act 6 main path and green path (4 min).

## Reset for the next demo

1. Make sure every demo change is reverted on `main` through a PR: the GitHub **Revert** button on the merged PR, or `git revert --no-edit HEAD` (squash merge) / `git revert -m 1 <merge sha>` (merge commit) on a new branch.
2. Wait for CD to finish green (dev run: "All 10 gold quality checks passed"; prod deployed and run).
3. Delete the demo branches (`demo/*`) in GitHub.
4. Check the baseline with queries 1-3 of [query_bank.md](query_bank.md).

## Q&A backup

| Question | Answer |
| --- | --- |
| Why not Gitflow (develop / release branches)? | Trunk-based: short branches into `main`, and `main` is always deployable. The environments are bundle targets, not branches. |
| What if two developers deploy dev at once? | Development mode prefixes every resource with the user (`[dev <user>]`, `dev_<user>_` schemas), so each developer gets an isolated copy in the same workspace. |
| What if someone deletes a resource from the YAML? | The next deploy deletes it in the workspace. Deleting schemas, volumes or pipelines needs `--auto-approve` because data can be lost; CD would stop and show the plan, and PR review catches it first. |
| Why is there no Git folder in prod? | Prod is deployed only by CD with the service principal into the bundle's `root_path`; nobody edits code in prod, so changes always come from `main`. |
| How does prod differ from dev? | Only target values: workspace host, catalog `dabs_demo_prd`, `run_as` service principal, permissions, schedule unpaused. The SQL and YAML are identical. |
| How do you add staging? | Add a `stg` target and GitHub environment, and a `deploy-stg` job between dev and prod in CD (see the README). |

## If something breaks live

| Symptom | Fix |
| --- | --- |
| CLI: `cannot resolve bundle auth configuration` or token expired | `databricks auth login --host https://dbc-e966d4c9-969b.cloud.databricks.com/` |
| CD is slow (pipeline or warehouse cold start) | Keep talking through the pipeline graph; the dev run takes about 2-4 minutes |
| `Deploy (prod)` is waiting | It needs approval: open the run in GitHub Actions and click **Review deployments** |
| CD auth error mentioning scopes (`all-apis`) | The OAuth secret must be a plain service principal secret without restricted scopes; generate a new one and update `DATABRICKS_CLIENT_SECRET` in the environment |
| `validate_gold` fails on the green path | Read the failing check in the task output; if it is freshness, run the whole job (it lands a new batch first) |
| GitHub is unavailable | Use the fallback without GitHub in act 6 |

## After the demo

```bash
databricks bundle destroy --target dev     # deletes the dev job, pipeline, schemas, tables and landed files
```

The prod deployment is managed only by CD; do not destroy it from a laptop.
