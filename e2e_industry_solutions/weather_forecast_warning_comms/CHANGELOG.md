# Changelog

Keep a Changelog + SemVer (MAJOR: breaking, MINOR: features, PATCH: fixes). Each PR adds entries
under `[Unreleased]`; its last commit moves them to the new version. Full history: git log.

## [Unreleased]

### Changed

* PLAN roadmap: pending decisions on bundling the Genie space and the Lakebase grants.

## [1.6.1] - 2026-11-29

### Changed

* PLAN, DECISIONS, README and CHANGELOG condensed for customer demos (history in git log).
* Wind warning threshold 60 -> 70 km/h gusts (DECISIONS #14): Nicaraguan warned cells 106 -> 37.
* Evidence: full 7-country run; Genie benchmarks rewritten to hold whatever the weather (7/7).

## [1.6.0] - 2026-11-29

### Added

* Genie agent over gold and `dim_town`: instructions, joins, filters, 3 example SQLs, 4 sample
  questions, 7 benchmarks (7/7); config exported to `src/genie_space.yml`.
* `src/governance.sql`: `domain`/`license` tags, gold-only grant for the app service principal.
* App redesign: country map with flagged towns, counters instead of the chart, UI in the chosen
  language only (`maps.py`); light/dark, phone layout (`assets/style.css`).

### Changed

* Evidence merged into `evidence/evidence.md`; ARCHITECTURE.md and CHANGELOG.md compressed (size limits).

## [1.5.0] - 2026-11-29

* Added: Lakebase project and snapshot synced tables (summary, advisories), `sync_*` job tasks;
  Dash citizen app (country -> town -> language -> persona, chart, advisory, feedback to Lakebase);
  7-day advisories (days 1-3 warnings, days 4-7 outlook; numbers check covers both).
* Changed: region Central America at 10 km (grid v3, 5,233 cells; CR/PA ids unchanged); towns =
  capitals + places >= 30,000 (192); `run_date` = local day in `refresh_timezone`; gold takes
  each cell's newest ingest; dev schedule paused.
* Fixed: a GDACS outage no longer fails the daily run (`gdacs_unavailable` marker).

## [1.0.0] to [1.4.0] - 2026-11-11 to 2026-11-28

* Bundle, catalogs and landing volume; ingestion job (rate limits, call budget, resumable batches,
  lineage); medallion pipeline with expectations; risk flags, `dim_town` and `ai_query` advisories.
