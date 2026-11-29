# Decisions and Trade-offs - Weather Forecast Warning Comms

Log of design decisions (owner: Jose Alberto Salazar Jimenez). See PLAN.md for the build plan.

| # | Decision | Alternatives considered | Why |
| --- | --- | --- | --- |
| 1 | Public sector (civil protection) framing | Insurance, agriculture, utilities | Clearest citizen-facing value; farmers covered as a user type |
| 2 | Region: Central America (GT, BZ, SV, HN, NI, CR, PA); was PE, EC, CO, PA, CR until 2026-11-29 | Single country; South America | Owner's choice: one connected region and the ENSO Dry Corridor; fits the quota at 10 km |
| 3 | One refresh per day (batch) | Hourly / streaming | Enough for preventive advisories; keeps API use in free tier and cost low |
| 4 | Grid 10 km everywhere (5,233 cells) + towns: capitals (PPLC/PPLA) and places >= 30,000 (192), nearest cell | 20 km for large countries; pop >= 100k or top 5 (missed Cartago, Heredia, Puntarenas); >= 20,000 (~269 towns) | 5,233 calls/day fits the free quota; capitals cover every province and department |
| 5 | Dash (Plotly) app | Streamlit (rejected by owner), FastAPI + React | Python only, explicit callbacks, few files (scorer limit) |
| 6 | LLM: system.ai qwen3-next-80b-a3b-instruct, fallback gpt-oss-20b | Frontier paid models | Open-weight, low cost; good Spanish in smoke test |
| 7 | Cached batch advisories in gold | On-demand generation per request | Cost and latency control; on-demand only for free-text Q&A |
| 8 | Lakebase for app reads/writes | App querying a SQL warehouse | Low-latency reads and OLTP writes for feedback |
| 9 | Citizen feedback as weak labels | Treat as ground truth | Noisy and biased; used for skill metrics and features, not sole labels |
| 10 | Horizon: yesterday + today + 11 days per run (13 days); the past builds up from stored runs | 23 days (11 past + 12 ahead); 16 days, hourly | 23 days = 1.64 calls/point (13.2k/day, over the free 10k); 13 days = 1 call/point |
| 11 | Land mask: Natural Earth 10m land minus lakes, global lattice | Bounding boxes, H3; keeping lake cells | No ocean or lake points; stable ids; lake cells had lake-surface values (Titicaca ~-10 C) |
| 12 | No history backfill in the PoC (was: past 11 days + 2-year ERA5 sample) | 91-day window; full-grid ERA5 | Size limits; full ERA5 ~420k calls; code in commit 7a9aad3 |
| 13 | Every row tagged `data_source`, `source_model`, `request_mode` + `dim_data_source` from one registry | Infer source from folder only | Sources mix (forecast past days vs ERA5 reanalysis); lineage must stay visible in silver/gold and the app |
| 14 | One workspace, separate catalogs: `weather_forecast_warnings_comms_dev` (dev) and `weather_forecast_warnings_comms` (prod) | Separate prod workspace; per-user dev schemas | Development mode does not rename tables; catalogs isolate tables cleanly with little setup. Separate prod workspace + SP is the customer recommendation |
| 15 | PoC scope: every FE Bar stage at its smallest working size; GenAI advisories on rule-based flags | Trained 72h model + serving, feedback sync, user profiles | Due date, scorer limits; a model needs labelled history (PLAN.md section 7) |
