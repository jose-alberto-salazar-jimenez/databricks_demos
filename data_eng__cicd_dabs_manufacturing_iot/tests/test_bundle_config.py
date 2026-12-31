"""Fast, offline checks of the bundle configuration and SQL sources (no Databricks connection needed).

Run from the bundle root: `pip install pytest pyyaml && pytest -v`.
These run in CI before `databricks bundle validate`, so obvious mistakes fail in seconds.
"""

from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parent.parent
RESOURCES = ROOT / "resources"


def _load(path: Path) -> dict:
    with path.open() as f:
        return yaml.safe_load(f) or {}


@pytest.fixture(scope="module")
def bundle() -> dict:
    return _load(ROOT / "databricks.yml")


@pytest.fixture(scope="module")
def resources() -> dict:
    """Merge every resources/*.yml file into one {resource_type: {key: definition}} dict."""
    merged: dict = {}
    for path in sorted(RESOURCES.glob("*.yml")):
        for rtype, items in (_load(path).get("resources") or {}).items():
            for key, definition in items.items():
                assert key not in merged.get(rtype, {}), f"duplicate {rtype}.{key} in {path.name}"
                merged.setdefault(rtype, {})[key] = definition
    return merged


# --- databricks.yml ---------------------------------------------------------------

def test_bundle_name(bundle):
    assert bundle["bundle"]["name"] == "data_eng__cicd_dabs_manufacturing_iot"
    assert "resources/*.yml" in bundle["include"]


def test_variables_have_defaults(bundle):
    variables = bundle["variables"]
    for name in ("catalog", "schema", "job_schedule_cron"):
        assert name in variables, f"missing variable {name}"
        assert variables[name].get("default") not in (None, ""), f"variable {name} has no default"
    # The serverless warehouse is resolved by name per workspace instead of a hard-coded ID
    assert variables["warehouse_id"].get("lookup", {}).get("warehouse"), "warehouse_id needs a lookup by warehouse name"


def test_targets(bundle):
    targets = bundle["targets"]
    assert set(targets) >= {"dev", "prod"}
    assert targets["dev"]["mode"] == "development"
    assert targets["dev"].get("default") is True
    assert targets["prod"]["mode"] == "production"
    assert targets["prod"]["variables"]["catalog"] != targets["dev"]["variables"]["catalog"]
    assert "root_path" in targets["prod"]["workspace"], "production mode needs an explicit root_path"
    for name in ("dev", "prod"):
        assert targets[name]["workspace"]["host"].startswith("https://")


# --- environment values (temporary demo workspaces) -------------------------------

def _refresh_module():
    import importlib.util

    spec = importlib.util.spec_from_file_location("refresh_environments", ROOT / "scripts/refresh_environments.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_docs_match_bundle_environments():
    """Every workspace URL and service principal ID in the docs is the one in databricks.yml (no stale links)."""
    import re

    refresh = _refresh_module()
    values = refresh.current_values(ROOT)
    assert values["dev_sp"], "record the dev service principal in the dev target comment of databricks.yml"
    hosts = {values["dev_host"].rstrip("/"), values["prod_host"].rstrip("/")}
    sps = {values["dev_sp"], values["prod_sp"]}
    for path in refresh.target_files(ROOT):
        text = path.read_text()
        for host in re.findall(r"https://[A-Za-z0-9.-]+\.cloud\.databricks\.com", text):
            assert host in hosts, f"{path.name}: {host} is not a target host; run scripts/refresh_environments.py"
        for sp in re.findall(refresh.UUID, text):
            assert sp in sps, f"{path.name}: {sp} is not a service principal of databricks.yml"


def test_refresh_environments_replaces_every_value(tmp_path):
    """The refresh script moves the bundle and the docs to new workspaces in one pass (dev and prod swap safely)."""
    import shutil

    refresh = _refresh_module()
    for name in ("databricks.yml", "README.md", "docs"):
        source = ROOT / name
        (shutil.copytree if source.is_dir() else shutil.copy)(source, tmp_path / name)
    old = refresh.current_values(tmp_path)
    new = {
        "dev_host": old["prod_host"],  # swapped on purpose: replacements must not chain
        "prod_host": "https://dbc-00000000-new1.cloud.databricks.com/",
        "dev_sp": "00000000-0000-4000-8000-000000000001",
        "prod_sp": "00000000-0000-4000-8000-000000000002",
        "dev_catalog": "demo_dev_new",
        "prod_catalog": "demo_prd_new",
    }
    args = [f"--{k.replace('_', '-')}={v}" for k, v in new.items()] + [f"--root={tmp_path}"]
    assert refresh.main(args) == 0
    after = refresh.current_values(tmp_path)
    assert {k: after[k] for k in new} == new
    text = "\n".join(p.read_text() for p in refresh.target_files(tmp_path))
    for key in ("dev_host", "dev_sp", "prod_sp", "dev_catalog", "prod_catalog"):
        assert old[key].rstrip("/") not in text, f"old {key} still present"
    assert new["prod_host"] in text and old["prod_host"] in text  # old prod host is now the dev host


def test_prod_permissions(bundle):
    prod = bundle["targets"]["prod"]
    managers = {p.get("service_principal_name") for p in prod["permissions"] if p["level"] == "CAN_MANAGE"}
    run_as = prod["run_as"]["service_principal_name"]
    assert run_as in managers, "the prod run_as service principal must also manage the deployed resources"


# --- resources --------------------------------------------------------------------

def test_expected_resources(resources):
    # one schema per medallion layer; the landing volume and the event log live in bronze
    assert set(resources["schemas"]) == {"manufacturing_iot_bronze", "manufacturing_iot_silver", "manufacturing_iot_gold"}
    for layer in ("bronze", "silver", "gold"):
        assert resources["schemas"][f"manufacturing_iot_{layer}"]["name"] == f"${{var.schema}}_{layer}"
    assert "landing" in resources["volumes"]
    assert "manufacturing_iot_pipeline" in resources["pipelines"]
    assert "manufacturing_iot_job" in resources["jobs"]


def test_pipeline_settings(resources):
    pipeline = resources["pipelines"]["manufacturing_iot_pipeline"]
    assert pipeline["serverless"] is True
    assert "landing_path" in pipeline["configuration"]
    assert pipeline["schema"] == "${resources.schemas.manufacturing_iot_bronze.name}", "default schema (event log) is bronze"
    assert "manufacturing_iot_bronze.name}/" in pipeline["configuration"]["landing_path"], "landing volume is in bronze"
    assert set(resources["schemas"]) == {f"manufacturing_iot_{layer}" for layer in ("bronze", "silver", "gold")}
    assert resources["volumes"]["landing"]["schema_name"] == "${resources.schemas.manufacturing_iot_bronze.name}"
    assert pipeline["configuration"]["catalog_name"] == "${var.catalog}"
    for layer in ("bronze", "silver", "gold"):
        assert pipeline["configuration"][f"{layer}_schema"] == f"${{resources.schemas.manufacturing_iot_{layer}.name}}"
    includes = [lib["glob"]["include"] for lib in pipeline["libraries"]]
    assert "../src/pipeline/transformations/**" in includes


def test_job_task_graph(resources):
    job = resources["jobs"]["manufacturing_iot_job"]
    tasks = {t["task_key"]: t for t in job["tasks"]}
    assert list(tasks) == ["generate_source_data", "refresh_pipeline", "validate_gold"]
    deps = {k: [d["task_key"] for d in t.get("depends_on", [])] for k, t in tasks.items()}
    assert deps == {
        "generate_source_data": [],
        "refresh_pipeline": ["generate_source_data"],
        "validate_gold": ["refresh_pipeline"],
    }
    assert tasks["refresh_pipeline"]["pipeline_task"]["pipeline_id"] == "${resources.pipelines.manufacturing_iot_pipeline.id}"
    assert tasks["validate_gold"]["sql_task"]["warehouse_id"] == "${var.warehouse_id}"
    assert {p["name"] for p in job["parameters"]} == {"catalog", "schema", "volume", "silver_schema", "gold_schema"}
    assert job["max_concurrent_runs"] == 1


def test_task_source_files_exist(resources):
    job = resources["jobs"]["manufacturing_iot_job"]
    tasks = {t["task_key"]: t for t in job["tasks"]}
    paths = [
        tasks["generate_source_data"]["notebook_task"]["notebook_path"],
        tasks["validate_gold"]["sql_task"]["file"]["path"],
    ]
    for rel in paths:
        assert (RESOURCES / rel).resolve().is_file(), f"missing task source {rel}"


# --- GitHub Actions workflows -------------------------------------------------------

def _workflow(kind: str) -> dict:
    """Read a workflow from the repo's .github/workflows/ (where GitHub runs it) or from the bundle's copy."""
    name = f"data_eng__cicd_dabs_manufacturing_iot_{kind}.yml"
    for folder in (ROOT.parent / ".github" / "workflows", ROOT / "github_workflows"):
        if (folder / name).is_file():
            return _load(folder / name)
    pytest.fail(f"workflow {name} not found")


def test_ci_job_names_match_required_checks():
    """The protect-main ruleset requires these exact check names (docs/github_setup.md)."""
    names = {job.get("name") for job in _workflow("ci")["jobs"].values()}
    assert {"Unit tests", "Validate bundle (dev)"} <= names


def test_cd_promotes_dev_then_prod():
    jobs = _workflow("cd")["jobs"]
    assert jobs["deploy-dev"]["needs"] == "unit-tests"
    assert jobs["deploy-prod"]["needs"] == "deploy-dev", "prod must wait for the dev run (quality gate)"
    assert jobs["deploy-dev"]["environment"] == "dev"
    assert jobs["deploy-prod"]["environment"] == "prod", "the prod environment holds the approval rule"
    dev_steps = " ".join(s.get("run", "") for s in jobs["deploy-dev"]["steps"])
    prod_steps = " ".join(s.get("run", "") for s in jobs["deploy-prod"]["steps"])
    assert "bundle run manufacturing_iot_job --target dev" in dev_steps
    assert "bundle deploy --target prod" in prod_steps


def test_cd_migration_options_are_opt_in():
    """Manual CD runs can allow destructive deploys and a full refresh; both are off unless chosen."""
    workflow = _workflow("cd")
    triggers = workflow.get("on", workflow.get(True))  # PyYAML reads the key `on` as boolean True
    inputs = triggers["workflow_dispatch"]["inputs"]
    for name in ("allow_destructive_deploy", "full_refresh"):
        assert inputs[name]["type"] == "boolean" and inputs[name]["default"] is False
    for job, target in (("deploy-dev", "dev"), ("deploy-prod", "prod")):
        steps = workflow["jobs"][job]["steps"]
        runs = [s.get("run", "") for s in steps]
        deploy = next(r for r in runs if "bundle deploy" in r)
        assert "--auto-approve" in deploy and "inputs.allow_destructive_deploy" in deploy, "auto-approve only on request"
        refresh = [s for s in steps if "--full-refresh-all" in s.get("run", "")]
        assert len(refresh) == 1 and refresh[0]["if"] == "inputs.full_refresh"
        assert f"--target {target} --full-refresh-all" in refresh[0]["run"]
        # land data before the full refresh (Auto Loader infers the schema from files), run the job after it
        land = runs.index(next(r for r in runs if "--only generate_source_data" in r))
        full = runs.index(refresh[0]["run"])
        job_run = max(i for i, r in enumerate(runs) if r.strip() == f"databricks bundle run manufacturing_iot_job --target {target}")
        assert land < full < job_run


# --- SQL sources ------------------------------------------------------------------

def test_generator_is_sql_notebook():
    text = (ROOT / "src/data_generator/generate_sources.sql").read_text()
    assert text.startswith("-- Databricks notebook source"), "DABs needs the header to deploy it as a notebook"
    for source in ("assets", "sensor_readings", "production_counts", "work_orders"):
        assert f"/{source}/batch_" in text, f"generator does not land {source}"


@pytest.mark.parametrize("layer", ["bronze", "silver", "gold"])
def test_pipeline_layers_exist(layer):
    text = (ROOT / f"src/pipeline/transformations/{layer}.sql").read_text()
    assert "CREATE OR REFRESH" in text
    assert "LIVE." not in text, "use dataset names, not the deprecated LIVE. prefix"


@pytest.mark.parametrize("layer", ["bronze", "silver", "gold"])
def test_pipeline_layers_target_their_schema(layer):
    """Every table or view a layer creates is published to that layer's schema."""
    import re

    text = (ROOT / f"src/pipeline/transformations/{layer}.sql").read_text()
    targets = re.findall(r"CREATE OR REFRESH (?:STREAMING TABLE|MATERIALIZED VIEW) (\S+)", text)
    targets += re.findall(r"AUTO CDC INTO (\S+)", text)
    assert targets, f"no CREATE targets in {layer}.sql"
    for target in targets:
        assert target.startswith(f"${{catalog_name}}.${{{layer}_schema}}.{layer}_"), f"{layer}.sql: {target} is not in the {layer} schema"


def test_production_windows_are_deduplicated():
    """Reruns re-send quarter-hour windows: silver must upsert by (machine_id, window_start), not append."""
    import re

    silver = (ROOT / "src/pipeline/transformations/silver.sql").read_text()
    flow = re.search(r"AUTO CDC INTO \S+\.silver_production_counts\n(.*?);", silver, re.S)
    assert flow, "silver_production_counts must be fed by an AUTO CDC flow"
    assert "KEYS (machine_id, window_start)" in flow.group(1)
    assert "SCD TYPE 1" in flow.group(1)
    generator = (ROOT / "src/data_generator/generate_sources.sql").read_text()
    assert "minute(batch_end) % 15" in generator, "PLC windows must be aligned to quarter hours to be deduplicated"


def test_sensor_readings_are_deduplicated():
    """Reruns re-send readings for the same minutes: silver must upsert by (machine_id, sensor_type, event_ts)."""
    import re

    silver = (ROOT / "src/pipeline/transformations/silver.sql").read_text()
    flow = re.search(r"AUTO CDC INTO \S+\.silver_sensor_readings\n(.*?);", silver, re.S)
    assert flow, "silver_sensor_readings must be fed by an AUTO CDC flow"
    assert "KEYS (machine_id, sensor_type, event_ts)" in flow.group(1)
    assert "SCD TYPE 1" in flow.group(1)
    generator = (ROOT / "src/data_generator/generate_sources.sql").read_text()
    assert "date_trunc('MINUTE', current_timestamp())" in generator, "readings must be on whole minutes to be deduplicated"


def test_gold_columns_have_comments():
    """Every gold materialized view declares a column list where each column has a type and a COMMENT."""
    import re

    gold = (ROOT / "src/pipeline/transformations/gold.sql").read_text()
    blocks = re.findall(r"MATERIALIZED VIEW \S*?\.?(\w+) \(\n(.*?)\n\)\nCOMMENT", gold, re.S)
    assert {name for name, _ in blocks} == {
        "gold_machine_oee", "gold_sensor_health", "gold_maintenance_summary", "gold_plant_daily_kpis"
    }
    for name, body in blocks:
        for line in body.splitlines():
            assert re.match(r"^\s+\w+\s+[A-Z]+\s+COMMENT '[^']+',?$", line), f"{name}: column without type/comment: {line!r}"


def test_gold_tables_are_validated():
    gold = (ROOT / "src/pipeline/transformations/gold.sql").read_text()
    checks = (ROOT / "src/quality/validate_gold.sql").read_text()
    assert "raise_error" in checks
    for table in ("gold_machine_oee", "gold_sensor_health", "gold_maintenance_summary", "gold_plant_daily_kpis"):
        assert f".{table} (" in gold
        assert table in checks, f"{table} has no quality check"
