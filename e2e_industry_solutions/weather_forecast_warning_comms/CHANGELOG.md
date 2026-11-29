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

### Added

* Genie space over gold and `dim_town` (instructions, 2 example SQLs, 4 sample questions).
* `src/governance.sql`: `domain`/`license` tags, gold-only grant for the app service principal.
* `evidence/phase5_genie_governance.md`; changelog 1.4.0 and evidence summarized (size limits).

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
* `evidence/phase4_lakebase_app.md`; changelog 1.3.0 summarized (size limits).

### Fixed

* A GDACS outage no longer fails the daily run: the country gets a `gdacs_unavailable` marker.

Versions before 1.5.0 are summarized; full entries are in git history (e.g. commit 7a9aad3).

## [1.4.0] - 2026-11-28

* Risk flags in gold (rain >= 50 mm/day, apparent heat >= 41 C, gusts >= 60 km/h), `dim_town`, and
  `gold.advisories` (`ai_query`, `system.ai` models with fallback, `numbers_ok` guardrail).
* PoC scope in PLAN.md (DECISIONS #15); `ingest_sources` in source format; history backfills
  removed for size (last in commit 7a9aad3).

## [1.3.0] - 2026-11-28

* Medallion pipeline (serverless SDP, `medallion` task in `daily_refresh`): bronze Auto Loader
  tables; silver `dim_location`, `weather_forecast_daily`, `enso_phase_monthly`, `extreme_events`;
  gold `location_weather_summary`; expectations on ids, dates, coordinates and ranges.
* New workspace; land grid v2 without Natural Earth lakes (8,060 -> 8,041 cells); silver keeps the
  latest ingest per cell and run_date; bronze SQL and evidence files merged (file limit).
* Known issue, fixed in 1.5.0: a GDACS outage failed the whole daily run.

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
