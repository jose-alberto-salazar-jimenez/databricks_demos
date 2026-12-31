# Databricks Demos

Customer enablement demos for Databricks.

This repo collects practical examples that help customers learn and adopt Databricks, including:

- **Jobs** — scheduled and triggered workloads
- **Pipelines** — Lakeflow / Delta Live Tables and related data pipelines
- **DABs** — Databricks Asset Bundles for packaging and deploying assets

Use these demos as starting points for workshops, POCs, and enablement sessions.

## Demos

| Demo | What it shows |
| --- | --- |
| [cicd_dabs__data_eng__supply_chain](cicd_dabs__data_eng__supply_chain/README.md) | CI/CD with Declarative Automation Bundles + GitHub Actions: simulated Salesforce, Excel, ERP, logistics and IoT sources -> Lakeflow Spark Declarative Pipeline (bronze/silver/gold) -> Lakeflow Job, promoted dev -> prod |
| [data_eng__cicd_dabs_manufacturing_iot](data_eng__cicd_dabs_manufacturing_iot/README.md) | CI/CD with Declarative Automation Bundles + GitHub Actions for a manufacturing IoT pipeline, all SQL: synthetic sensor, PLC, CMMS and asset sources -> Lakeflow Spark Declarative Pipeline (bronze/silver/gold, expectations, SCD Type 2, AUTO CDC dedup, OEE) -> Lakeflow Job with a SQL quality gate, promoted dev -> prod |
| [api_autoloader__data_eng__open_meteo_weather](api_autoloader__data_eng__open_meteo_weather/README.md) | Incremental daily REST API ingestion (Open-Meteo weather for a lat/lon grid, default Costa Rica +/-10 deg): land raw JSON in a UC volume -> Auto Loader bronze -> silver MERGE, as a parameterized serverless Lakeflow Job |
| [analytics__metric_views_genie__saas_business_metrics](analytics__metric_views_genie__saas_business_metrics/README.md) | Unity Catalog metric views as a governed semantic layer for SaaS business metrics (MRR/ARR semiadditive, churn, NRR, MoM/YoY and trailing-12-month measures) on synthetic subscription data -> two Genie Agents (finance/RevOps and customer success) with benchmarks -> certification, deprecation and Discover domains/Pages |
| [governance__fine_grained_controls__sales_finance_hr](governance__fine_grained_controls__sales_finance_hr/README.md) | Unity Catalog fine-grained access control on synthetic sales, finance and HR data: governed tags and Data Classification -> ABAC row filter and column mask policies (region-scoped rows, PII and financial masking, managers see only their own team's reviews) -> classic table-level RLS / CLM comparison, de-identified views and audit queries |
