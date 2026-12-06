# Decisions and Trade-offs

Design decisions (owner: Jose Alberto Salazar Jimenez).

| # | Decision | Alternatives | Why |
| --- | --- | --- | --- |
| 1 | Public sector (civil protection) framing | Insurance, agriculture, utilities | Clearest citizen value; farmers as a persona |
| 2 | Central America, 7 countries | One country; South America | One connected region and the ENSO Dry Corridor |
| 3 | One batch refresh per day | Hourly, streaming | Enough for preventive advisories; low cost |
| 4 | 10 km land grid (5,233 cells, lakes removed, stable ids) + 192 towns (capitals, places of 30,000+) on their nearest cell | 20 km; bigger towns only; H3 | 1 API call per cell fits the free quota; every province covered |
| 5 | Dash (Plotly) app | Streamlit, FastAPI + React | Python only, explicit callbacks, few files |
| 6 | `system.ai` qwen3-next-80b-a3b-instruct, fallback gpt-oss-20b | Frontier paid models | Open-weight, low cost, good Spanish |
| 7 | Advisories cached in gold, rebuilt daily | Generated per request | Cost and latency control |
| 8 | Lakebase for app reads and writes | App on a SQL warehouse | Low-latency reads, OLTP feedback writes |
| 9 | Citizen feedback as weak labels | Ground truth | Noisy and biased; for skill metrics and features |
| 10 | Yesterday + today + 11 days per run; history builds up; no backfill yet | 23 days; 2-year reanalysis | 23 days costs 1.64 calls per cell, over the free tier |
| 11 | Every row tagged with its source (`data_source`, `source_model`, `request_mode`) | Infer from folders | Forecast and reanalysis values must stay distinguishable |
| 12 | One workspace, one catalog per environment | Separate prod workspace | Little setup; customers should run prod separately, deployed by a service principal |
| 13 | Rule-based flags + GenAI advisories, no trained model yet | Trained 72h model + serving | A model needs labelled history first |
| 14 | Wind warning at gusts >= 70 km/h, one rule for the region | 60 km/h; per-country thresholds | At 60, seasonal gap winds flagged 9 Nicaraguan towns, 7 within 3 km/h of the limit; agencies would tune per region |
| 15 | Grants and Genie space applied by the job's `setup_access` task from repo config | Bundle `postgres_roles`, `genie_spaces` resources | Roles cannot grant tables; the Genie definition (10.5k chars) exceeds the 9k file limit; the task converges every run |

Open-Meteo's free tier is non-commercial: confirm the terms (or use a paid plan) before customer use.
