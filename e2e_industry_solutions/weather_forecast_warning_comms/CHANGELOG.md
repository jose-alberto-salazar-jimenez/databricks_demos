# Changelog

Keep a Changelog + SemVer (MAJOR: breaking, MINOR: features, PATCH: fixes). Each PR adds entries
under `[Unreleased]`; its last commit moves them to the new version. Full history: git log.

## [Unreleased]

## [1.7.0] - 2026-12-06

### Added

* `setup_access` job task (DECISIONS #15): UC tags and grants, the app's Lakebase grants and the
  Genie space from `src/genie_space.yml`, idempotent per target; replaces `src/governance.sql`.

### Changed

* PLAN: buyers (funder, early-warning lead) with KPIs, measured baseline and targets.
* Evidence condensed; prod cost per day from `system.billing`.

## [1.6.1] - 2026-11-29

* Docs condensed for customer demos; wind warning 60 -> 70 km/h gusts (DECISIONS #14); Genie
  benchmarks rewritten to hold whatever the weather (7/7).

## [1.0.0] to [1.6.0] - 2026-11-11 to 2026-11-29

* Bundle, catalogs, landing volume; ingestion job (rate limits, call budget, resumable batches,
  lineage); medallion pipeline with expectations; risk flags, `dim_town`, `ai_query` advisories
  with a numbers check; Lakebase synced tables and the Dash app with feedback; Genie agent;
  Central America at 10 km (5,233 cells, 192 towns); a GDACS outage is not fatal.
