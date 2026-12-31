# GitHub setup for data_eng__cicd_dabs_manufacturing_iot

Step-by-step setup of the CI/CD flow: service principals, GitHub environments and secrets, workflows and branch protection.
It assumes the demo lives in a folder `data_eng__cicd_dabs_manufacturing_iot/` of a repository (for example `databricks_demos`).

## 1. Service principals (one per workspace)

Create one service principal per environment, for example `sp-cicd-<initials>-<yyyymm>-demo-dev` and `sp-cicd-<initials>-<yyyymm>-demo-prd`. The ones used by this demo:

| Environment | Workspace | Service principal (application ID) |
| --- | --- | --- |
| dev | `https://dbc-e966d4c9-969b.cloud.databricks.com/` | `5f240abe-7d88-4251-b45a-1a849c8369d0` |
| prod | `https://dbc-992e1b3e-7b1e.cloud.databricks.com/` | `1565ee14-cea7-4c3c-a115-9dbc6971f675` |

These values live in `databricks.yml` (target hosts, the prod `run_as` and `CAN_MANAGE` permission, and the dev service principal in the comment of the dev target). Demo workspaces are temporary: for a new pair, run `python scripts/refresh_environments.py --dev-host ... --prod-host ... --dev-sp ... --prod-sp ...` from the bundle root to replace them in `databricks.yml` and every doc at once, then update the secrets of step 2.

1. In each workspace go to **Settings > Identity and access > Service principals > Add service principal**.
2. Open the service principal, go to **Secrets > Generate secret** and copy the **Client ID** and **Secret** (the secret is shown once).
3. Give it the **Workspace access** entitlement (and **Databricks SQL access** for the SQL task).
4. Grant it the Unity Catalog privileges the bundle needs on its catalog:

| Workspace | Catalog | Privileges |
| --- | --- | --- |
| dev | `dabs_demo_dev` | `USE CATALOG`, `CREATE SCHEMA` |
| prod | `dabs_demo_prd` | `USE CATALOG`, `CREATE SCHEMA` |

The service principal then owns the schemas, the volume, the pipeline tables and the job it deploys.

Grant them from a SQL editor in each workspace (as a catalog owner or metastore admin):

```sql
-- dev workspace
GRANT USE CATALOG, CREATE SCHEMA ON CATALOG dabs_demo_dev TO `5f240abe-7d88-4251-b45a-1a849c8369d0`;
-- prod workspace
GRANT USE CATALOG, CREATE SCHEMA ON CATALOG dabs_demo_prd TO `1565ee14-cea7-4c3c-a115-9dbc6971f675`;
```

Check them in each new workspace with `SHOW GRANTS ON CATALOG <catalog>`.

5. Grant it **CAN USE** on the SQL warehouse used by the `validate_gold` task (`warehouse_id` variable). The bundle looks up the serverless warehouse named `Serverless Starter Warehouse` in each workspace, so no ID is needed. In each workspace, check that a warehouse with that name exists and that the service principal can use it (for example through the `users` group).
6. Serverless compute must be enabled in both workspaces (pipeline and notebook task run on serverless).

## 2. GitHub environments and secrets

In the repository go to **Settings > Environments** and create two environments: `dev` and `prod`.
Add these **environment secrets** to each:

| Secret | dev | prod |
| --- | --- | --- |
| `DATABRICKS_HOST` | `https://dbc-e966d4c9-969b.cloud.databricks.com/` | `https://dbc-992e1b3e-7b1e.cloud.databricks.com/` |
| `DATABRICKS_CLIENT_ID` | `5f240abe-7d88-4251-b45a-1a849c8369d0` | `1565ee14-cea7-4c3c-a115-9dbc6971f675` |
| `DATABRICKS_CLIENT_SECRET` | OAuth secret of the dev service principal | OAuth secret of the prod service principal |

The host in the secret must match the `workspace.host` of the target in `databricks.yml`.

Recommended for `prod`: **Required reviewers** (manual approval before deploy) and **Deployment branches and tags = Selected branches: main**.

## 3. Workflows

GitHub only runs workflows stored in `.github/workflows/` at the repository root. Copy both files:

```bash
mkdir -p .github/workflows
cp data_eng__cicd_dabs_manufacturing_iot/github_workflows/data_eng__cicd_dabs_manufacturing_iot_ci.yml .github/workflows/
cp data_eng__cicd_dabs_manufacturing_iot/github_workflows/data_eng__cicd_dabs_manufacturing_iot_cd.yml .github/workflows/
```

| Workflow | Trigger | Jobs |
| --- | --- | --- |
| CI | pull request to `main` (only when the demo folder changes) | `Unit tests` (pytest) -> `Validate bundle (dev)` |
| CD | push / merge to `main` touching the demo folder, or manual (**Run workflow**) | `Unit tests` -> `Deploy and run (dev)` -> `Deploy (prod)` |

`Deploy and run (dev)` runs the job end to end; if the `validate_gold` quality gate fails, prod is not deployed. `Deploy (prod)` deploys and then runs the job once in prod.

### Manual CD run for one-off migrations

**Actions > CD - data_eng__cicd_dabs_manufacturing_iot > Run workflow** (branch `main`) has two options, both off by default and always off for runs triggered by a merge:

| Option | What it does in dev and then prod | When to use it |
| --- | --- | --- |
| `allow_destructive_deploy` | `bundle deploy --auto-approve` | The deploy log shows "This action will result in the deletion or recreation of ..." and the deploy step failed because CI cannot answer the prompt. Read the list first: data in deleted schemas and managed volumes is lost |
| `full_refresh` | lands one batch (`bundle run manufacturing_iot_job --only generate_source_data`), then `bundle run manufacturing_iot_pipeline --full-refresh-all`, then the normal job run with the quality gate | The pipeline fails after a change of a streaming source, such as a new landing path (`CF_PARTITON_INFERENCE_ERROR`); a full refresh rebuilds every table from the files in the landing volume |

Example: the move of the landing volume into the bronze schema needs both options once. The merge run stops at **Deploy bundle** in dev; then run the workflow manually with both options checked.

## 4. Branch protection (`protect-main` ruleset)

**Settings > Rules > Rulesets > New branch ruleset**:

* Name: `protect-main`, Enforcement: Active, Target: default branch.
* Restrict deletions, Block force pushes.
* Require a pull request before merging (1 approval for a team; 0 for a solo demo).
* Require status checks to pass: `Unit tests` and `Validate bundle (dev)` (they appear in the list after the CI workflow ran once).

## 5. First run checklist

1. Open a pull request that changes a file in the demo folder: CI runs both checks.
2. Merge it: CD deploys to dev, runs `manufacturing_iot_job` (generate -> pipeline -> quality gate), then deploys to prod and runs the job once there.
3. After that, the prod job runs hourly from its schedule (in dev it is paused by development mode).

## Troubleshooting

| Symptom | Likely cause |
| --- | --- |
| `cannot resolve bundle auth configuration` | `DATABRICKS_HOST` secret missing or different from the target host |
| `PERMISSION_DENIED ... CREATE SCHEMA` | Service principal lacks `USE CATALOG` / `CREATE SCHEMA` on the catalog |
| Prod deploy fails on `run_as` | The prod `DATABRICKS_CLIENT_ID` is not `1565ee14-cea7-4c3c-a115-9dbc6971f675`: either use that service principal, or give the deploying identity the Service Principal User role on it, or change `run_as` in `databricks.yml` |
| Validate / deploy fails resolving `warehouse_id` | No warehouse named `Serverless Starter Warehouse` in that workspace, or the service principal cannot see it: rename the lookup or set `warehouse_id: <id>` in the target |
| `validate_gold` fails with a warehouse permission error | The service principal lacks CAN USE on the warehouse |
| `validate_gold` fails with `USER_RAISED_EXCEPTION` | A data quality check failed: the message lists the failing checks |
| Pipeline fails on `read_files` with path not found | Pipeline ran before the generator landed data; run the job, not the pipeline alone |
| Deploy fails: "the deployment requires destructive actions, but current console does not support prompting" | The change deletes or recreates a schema, volume or pipeline; review the list in the log, then run CD manually with `allow_destructive_deploy` |
| Bronze flows fail with `CF_PARTITON_INFERENCE_ERROR` | The landing path changed; run CD manually with `full_refresh` |
