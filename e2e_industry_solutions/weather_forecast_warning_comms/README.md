# Weather Forecast Warning Comms

Location-aware, multilingual early-warning communications for weather, extreme events and
ENSO, built end to end on Databricks for civil protection agencies in Central America
(Guatemala, Belize, El Salvador, Honduras, Nicaragua, Costa Rica, Panama).

Status: proof of concept, all six FE Bar stages running in dev. Problem, scope and roadmap:
[PLAN.md](PLAN.md); design: [ARCHITECTURE.md](ARCHITECTURE.md), [DECISIONS.md](DECISIONS.md);
results: [evidence/evidence.md](evidence/evidence.md); versions: [CHANGELOG.md](CHANGELOG.md).

A citizen, farmer or municipal officer picks a country (map) and town and sees, in Spanish or
English: the days 1-3 advisory type (flag: warning or not), min/max temperature and rain, the
days 4-7 outlook and an LLM advisory for their persona; then reports what they experienced
(stored in Lakebase). Analysts query the gold tables through a Genie agent.

Stack: Lakeflow Jobs + Spark Declarative Pipelines, Unity Catalog, `ai_query` on `system.ai`,
Lakebase, Genie, Databricks Apps (Dash), Declarative Automation Bundles. Data: Open-Meteo, NOAA
CPC ONI, GDACS, GeoNames, Natural Earth (public); no customer data or credentials.

## Repository layout

```
weather_forecast_warning_comms/
  databricks.yml      Bundle definition (dev / prod targets)
  resources/          Job, pipeline, volume, app, Lakebase
  src/ingestion/      API landing to the UC volume
  src/pipeline/       SDP bronze / silver / gold
  src/app/            Dash application (phone layout, light/dark)
  src/genie_space.yml Genie agent config; src/governance.sql tags and grants
  evidence/           evidence.md: measured results per stage
  *.md                Documentation
```

## Getting started

1. Install the Databricks CLI and authenticate to your workspace (OAuth, no tokens in files).
2. From this folder: `databricks bundle validate -t dev`, then `databricks bundle deploy -t dev`.
3. Run the daily job once (ingestion, then the medallion pipeline):
   `databricks bundle run -t dev daily_refresh`.
4. Start the app with `databricks bundle run -t dev citizen_app`; apply `src/governance.sql` once.

Contributing: feature branch, entry under `[Unreleased]` in CHANGELOG.md, pull request.
