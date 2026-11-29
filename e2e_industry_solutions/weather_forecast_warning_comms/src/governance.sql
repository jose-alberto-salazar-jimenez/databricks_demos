-- Run once per catalog ({catalog}, {app_sp} = app service principal). No personal data in UC
-- (feedback lives in Lakebase), so the governed `pii` tag has nothing to mark.
SET TAG ON SCHEMA {catalog}.bronze domain = weather_warnings;
SET TAG ON SCHEMA {catalog}.silver domain = weather_warnings;
SET TAG ON SCHEMA {catalog}.gold domain = weather_warnings;
-- Open-Meteo and GeoNames are CC-BY 4.0: attribution travels with the data.
SET TAG ON TABLE {catalog}.gold.location_weather_summary license = `CC-BY-4.0`;
SET TAG ON TABLE {catalog}.gold.advisories license = `CC-BY-4.0`;
SET TAG ON TABLE {catalog}.silver.dim_town license = `CC-BY-4.0`;
-- Least privilege: the app identity reads gold only.
GRANT USE CATALOG ON CATALOG {catalog} TO `{app_sp}`;
GRANT USE SCHEMA, SELECT ON SCHEMA {catalog}.gold TO `{app_sp}`;
