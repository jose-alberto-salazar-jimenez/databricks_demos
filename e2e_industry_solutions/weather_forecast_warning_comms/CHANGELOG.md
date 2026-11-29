# Changelog

All notable changes to this project are documented here.
Format based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/); versions follow
[Semantic Versioning](https://semver.org/) (MAJOR.MINOR.PATCH).

How to use:

* Every pull request adds its entries under `[Unreleased]` (Added, Changed, Fixed, Removed).
* The last commit of the same PR moves them under the new version with the expected merge date
  (no separate changelog PRs): MAJOR for breaking changes (e.g. table or API contract), MINOR for
  new features, PATCH for fixes and configuration.

## [Unreleased]

## [1.5.0] - 2026-11-29

### Added

* Lakebase (`resources/citizen_app.app.yml`, bundle Beta): project, branch, endpoint and snapshot
  synced tables for the gold summary and advisories; `daily_series` column for the app chart.
* Citizen app (`src/app/`, Dash): country -> town -> language -> persona filters, warnings and
  outlook, 13-day chart, advisory (only `numbers_ok`), feedback to `app.citizen_feedback` in Lakebase.
* `daily_refresh`: `sync_summary` and `sync_advisories` tasks after `medallion`.
* 7-day advisories: warnings for days 1-3, outlook for days 4-7 (`outlook` and `*_4_7_*` columns in
  gold, same thresholds); the numbers check covers both windows.

### Changed

* Region: Central America (GT, BZ, SV, HN, NI, CR, PA) at 10 km, grid v3 = 5,233 cells (CR/PA
  cell ids unchanged). Towns: capitals (PPLC/PPLA) and places >= 30,000, one per name: 192.
* `run_date` defaults to the local day in `refresh_timezone` (now `America/Costa_Rica`), matching
  Open-Meteo's local days; gold uses each cell's newest ingest instead of the highest run_date.
* Dev target: `refresh_pause_status: PAUSED`, so dev no longer runs daily on its own.

### Fixed

* A GDACS outage no longer fails the daily run: the country gets a `gdacs_unavailable` marker.

## [1.4.0] - 2026-11-28

### Added

* Risk flags in `gold.location_weather_summary` (next 3 days): heavy rain >= 50 mm/day, extreme
  heat (apparent) >= 41 C, strong wind (gusts) >= 60 km/h, plus 3-day maxima and `warnings`.
* `silver.dim_town`: 109 main towns (GeoNames) mapped to the nearest land cell.
* `gold.advisories`: `ai_query` advisories per town, language (ES/EN) and user type, fallback model
  on failure, `numbers_ok` guardrail column and `numbers_from_forecast` expectation.
* `evidence/phase3_advisories.md` with counts, guardrail results and a reviewed sample.

### Changed

* LLM variables use Unity Catalog model service names (`system.ai.qwen3-next-80b-a3b-instruct`,
  fallback `system.ai.gpt-oss-20b`) and are passed to the pipeline configuration.
* PLAN.md rewritten as the PoC scope: every FE Bar stage at its smallest working size, GenAI
  advisories on rule-based risk flags, deferred items with reasons (DECISIONS.md #15).
* `ingest_sources` notebook in source format (`.py`, same cells; was `.ipynb`).
* ARCHITECTURE.md and README.md describe the PoC as built (no model endpoint, risk scores,
  feedback sync or column masks); evidence for phases 1-2 merged into one file.

### Removed

* History backfills (FE Bar size limits): `history_lib.py`, `backfill_sources`, `backfill.job.yml`,
  the `backfill_*` variables and the ERA5 source entry; last version in commit 7a9aad3.
* `evidence/phase3_pipeline.md`, merged into `evidence/phase1_2_foundation_ingestion.md`.

## [1.3.0] - 2026-11-28

### Added

* Medallion pipeline (`resources/medallion.pipeline.yml`, serverless SDP, SQL in `src/pipeline/`):
  bronze streaming tables `open_meteo_forecast_raw`, `enso_oni_raw`, `gdacs_events_raw` (Auto Loader
  on the landing volume); silver `dim_location`, `weather_forecast_daily` (daily arrays exploded),
  `enso_phase_monthly` (ONI parsed, phase at +/-0.5), `extreme_events` (deduplicated); gold
  `location_weather_summary` (today, past and next-days stats, latest ENSO phase). Expectations on
  ids, dates, coordinates and plausible ranges.
* `daily_refresh` job: `medallion` pipeline task after `ingest_sources`.
* `evidence/phase3_pipeline.md` with the Costa Rica test run, the full-grid run and the lake fix.

### Changed

* Workspace host moved to the new workspace (`dbc-9ce31297-2bf5`); catalogs and schemas recreated.
* Land grid v2 (`reference/grid_cells_v2`, `source_registry.GRID_DIR`): Natural Earth 10m lakes are
  removed, 8,060 -> 8,041 cells (14 Lago Titicaca, 5 Lago Gatun). Most forecast models gave Titicaca
  cells lake-surface highs near -10 C. Other cell ids are unchanged; v1 is kept for audit. New source
  `natural_earth_lakes`; backfills build the grid if it is missing.

### Fixed

* Silver forecast keeps the latest ingest per cell, run_date and request_mode, so overlapping
  re-runs of a run_date (test subset, then full grid) no longer duplicate cells.

### Removed

* To stay within the 30-file limit: the three bronze SQL files are merged into
  `src/pipeline/bronze/raw_sources.sql` (same tables and flows, so no reprocessing), and
  `evidence/phase1_foundation.md` + `phase2_ingestion.md` into `evidence/phase1_2_foundation_ingestion.md`.

### Known issues

* A GDACS outage (HTTP 400 / timeouts) fails `ingest_sources` and therefore the whole daily run.

Versions before 1.3.0 are summarized; full entries are in git history (e.g. commit 7a9aad3).

## [1.2.1] - 2026-11-20

* Optional daily schedule for the backfill job; the version bump is the last commit of each PR.

## [1.2.0] - 2026-11-20

* Phase 2 ingestion: `ingest_sources` notebook and `daily_refresh` job landing Natural Earth, a
  land grid, GeoNames, NOAA ONI, GDACS and Open-Meteo, with retries, free-tier rate limiting, a
  daily call budget and resumable, atomically written batches; source lineage columns from
  `source_registry.py`; +/- 11-day horizon; separate dev catalog; history backfills (removed 1.4.0).

## [1.1.0] - 2026-11-12

* Bundle skeleton (`databricks.yml`, dev/prod targets) and the managed landing volume.

## [1.0.0] - 2026-11-11

* Project folder, Unity Catalog catalog with bronze/silver/gold schemas, documentation, first decisions.
