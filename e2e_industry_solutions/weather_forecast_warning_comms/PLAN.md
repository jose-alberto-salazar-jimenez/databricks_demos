# Weather Forecast Warning Comms - Plan

Forecasts, extreme events and ENSO turned into local, multilingual, preventive advisories with
citizen feedback: a proof of concept on Databricks with public data only.

## 1. Customer problem and buyers

* Who: national civil protection agencies (e.g. CNE Costa Rica, CONRED Guatemala) that must
  warn people before floods, landslides, heat and drought.
* Pain: generic one-language bulletins are ignored; no feedback on forecast accuracy; ENSO risk
  is not made local. End users: citizens, farmers, municipalities (app); analysts (Genie).

| Buyer | Accountable for | Baseline -> PoC (measured) | Target |
| --- | --- | --- | --- |
| Civil protection director, disaster-risk budget owner (funds it) | Population covered by targeted warnings (Sendai target G), cost | 1 generic bulletin per country (assumed) -> 1,152 advisories/day: 192 towns x 2 languages x 3 audiences; prod $17/day at list price, $1.73 of it per daily data + AI run | Every town of 30,000+, < $10k/year |
| Head of the early-warning unit (runs it daily) | False alarms, time to publish, message accuracy | Wind 60 -> 70 km/h: Nicaraguan warned towns 9 -> 2; advisories with invented numbers 79 of 654 -> 0 published; ready ~06:07 daily, no staff time | Citizen-reported accuracy >= 80% per town after 90 days |

Decisions per buyer: #14 (wind threshold) and the numbers guardrail serve the unit head;
serverless and Lakebase scale-to-zero serve the budget owner.

## 2. Pilot region

Guatemala, Belize, El Salvador, Honduras, Nicaragua, Costa Rica, Panama: El Nino dries the
Pacific-side Dry Corridor and wets parts of the Caribbean side. 5,233 land cells at 10 km,
192 towns (capitals and places of 30,000+), Spanish and English.

## 3. Scope by Databricks capability

| Capability | Deliverable |
| --- | --- |
| Lakeflow | `daily_refresh` job: landing notebook -> SDP bronze/silver/gold with expectations -> Lakebase sync |
| Unity Catalog | Catalog per environment, comments, lineage, `domain`/`license` tags, gold-only grant for the app |
| GenAI | Rule-based flags in gold + `ai_query` advisories (2 languages x 3 personas), numbers guardrail |
| Lakebase | Synced summary and advisories; `citizen_feedback` written by the app |
| Genie Agent | Analyst space over gold: instructions, joins, filters, benchmarks (`src/genie_space.yml`) |
| App | Phone-style Dash app: country map, days 1-3 flag and counters, days 4-7 outlook, advisory, feedback |

## 4. Warnings and advisories

* Per cell: days 1-3 warnings and a less certain days 4-7 outlook for rain >= 50 mm/day, apparent
  temperature >= 41 C and gusts >= 70 km/h (DECISIONS #14).
* Per town, language and persona, daily: an LLM advisory from gold values only; `numbers_ok`
  rejects any other number and the app shows only passing rows.

## 5. Roadmap

| Item | Why not in the PoC |
| --- | --- |
| Trained 72h risk model + serving | Needs labelled history (reanalysis backfill, feedback) |
| Feedback to bronze, forecast skill metrics | Needs feedback volume; the write path exists |
| User profiles, map tiles, SMS channels | UX scale-out |
| Prod in its own workspace, deployed by a service principal | The demo runs in one workspace |

Results: evidence/evidence.md. Design: ARCHITECTURE.md, DECISIONS.md.
