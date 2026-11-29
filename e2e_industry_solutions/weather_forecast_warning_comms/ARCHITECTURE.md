# System Architecture

How the solution and the codebase are structured (Mermaid diagrams render on GitHub). PoC scope
and deferred parts: PLAN.md.

## 1. Logical architecture

```mermaid
flowchart TB
  apis[Open-Meteo, NOAA ONI, GDACS, GeoNames, Natural Earth] --> land
  subgraph Job[Lakeflow job daily_refresh - 05:00 Costa Rica]
    land[ingest_sources: 5,233 grid cells] --> vol[(UC volume bronze.landing)]
  end
  subgraph SDP[Spark Declarative Pipeline]
    b[bronze: raw streaming tables] --> s[silver: cells, towns, daily forecast, ENSO, events]
    s --> g[gold: summary + days 1-3 warnings + days 4-7 outlook]
    g --> adv[gold.advisories: ai_query, system.ai LLM]
  end
  vol --> b
  g --> genie[Genie agent: analysts]
  subgraph LB[Lakebase Postgres]
    synced[snapshot synced tables] --- fb[app.citizen_feedback]
  end
  g --> synced
  adv --> synced
  synced --> app[Dash app: citizens, farmers, municipalities]
  app --> fb
```

Job tasks: `ingest_sources` -> `medallion` -> `sync_summary` + `sync_advisories`. Advisories:
192 towns x 2 languages x 3 user types per day.

## 2. Data model (Unity Catalog)

Catalog `weather_forecast_warnings_comms`, schemas `bronze`, `silver`, `gold`.

```mermaid
erDiagram
  dim_location ||--o{ weather_forecast_daily : cell_id
  dim_location ||--|| location_weather_summary : cell_id
  dim_location ||--o{ dim_town : cell_id
  dim_town ||--o{ advisories : town_id
  dim_town ||--o{ citizen_feedback : town_id
```

* Grain: forecasts per cell, run date and target date; gold keeps each cell's newest run.
* `cell_id`: deterministic id from rounded lat/lon and grid size (10 km), stable across grid versions.
* `run_date`: local day in `refresh_timezone`, matching Open-Meteo's local days.
* Lineage: every landed row carries `data_source`, `source_url`, `source_model`, `request_mode`
  (from `source_registry.py`, also written to `reference/data_sources/sources.jsonl`).
* Governance (`src/governance.sql`): `domain` and `license` tags; the app service principal has
  SELECT on gold only. No personal data in UC; feedback lives in Lakebase.

## 3. Codebase

| Path | Responsibility | Runs on |
| --- | --- | --- |
| `databricks.yml`, `resources/` | Bundle: variables, dev/prod targets, job, pipeline, volume, Lakebase, app | CLI |
| `src/ingestion/` | `ingest_sources.py` notebook; `source_registry.py`, `ingest_lib.py` (retry, rate limits, Open-Meteo), `context_lib.py` (grid, GeoNames, ENSO, GDACS) | Serverless job |
| `src/pipeline/` | SDP SQL: `bronze/raw_sources.sql`, one file per silver/gold dataset | Serverless pipeline |
| `src/app/` | Dash app (`assets/style.css`: phone frame, light/dark) | Databricks Apps |
| `src/genie_space.yml`, `src/governance.sql` | Genie agent config, tags and grants (applied once) | Genie API, SQL |
| `evidence/evidence.md` | Measured results per stage | - |

Conventions: snake_case; configuration via bundle variables, no hard-coded ids; one module per
concern; every file under 9,000 characters.

## 4. Application

* Stateless instances on Databricks Apps; reads hit Lakebase only (no warehouse on the request path).
* Auth: app service principal, fresh OAuth token per connection; no secrets; bound SQL parameters.
* Country -> town -> language -> persona; only `numbers_ok` advisories are shown.

## 5. Environments

| Target | Catalog | Notes |
| --- | --- | --- |
| dev | `weather_forecast_warnings_comms_dev` | jobs prefixed `[dev <user>]`, schedule paused |
| prod | `weather_forecast_warnings_comms` | daily schedule via `refresh_pause_status` |

One workspace, separate catalogs; a customer deployment would put prod in its own workspace,
deployed by a service principal. Flow: feature branch -> PR -> merge to main -> deploy prod.

## 6. Non-functional design

* Cost: daily batch, serverless, open low-cost LLM, cached advisories.
* Limits: 5,233 calls/day within Open-Meteo's free tier (10k/day, 5k/hour, 600/min). One location
  is 1 call while <= 10 variables and <= 14 days; the notebook rate-limits (550/min, 4,800/hour)
  and stops a run over `daily_call_budget` (9,500).
* Horizon: yesterday + today + 11 days per run; the past builds up from stored runs.
* Reliability: idempotent loads per run date, resumable batches; a GDACS outage is recorded, not fatal.
* Quality and LLM safety: SDP expectations; values injected from gold; `numbers_ok` rejects other numbers.
