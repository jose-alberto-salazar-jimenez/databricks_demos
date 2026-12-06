# Databricks notebook source
# MAGIC %md
# MAGIC # Access and Genie setup
# MAGIC Last task of `daily_refresh`, idempotent: UC tags and the app's gold-only grant, its Lakebase grants
# MAGIC (bundles cannot grant tables) and the Genie space from `genie_space.yml` (too large for a
# MAGIC `genie_spaces` resource file). DECISIONS #15.

# COMMAND ----------

# MAGIC %pip install -q "psycopg[binary]>=3.1"

# COMMAND ----------

import hashlib, json, re, yaml, psycopg
from databricks.sdk import WorkspaceClient

P = ("catalog", "app_name", "endpoint", "warehouse_id", "genie_title")
for k in P:
    dbutils.widgets.text(k, "")
p = {k: dbutils.widgets.get(k) for k in P}
C, w = p["catalog"], WorkspaceClient()
sp = w.apps.get(p["app_name"]).service_principal_client_id
assert re.fullmatch(r"\w+", C) and re.fullmatch(r"[0-9a-f-]{36}", sp), "unexpected catalog or app identity"
# Tags (no personal data in UC: feedback lives in Lakebase); the app identity reads gold only.
for s in ("bronze", "silver", "gold"):
    spark.sql(f"SET TAG ON SCHEMA {C}.{s} domain = weather_warnings")
for t in ("gold.location_weather_summary", "gold.advisories", "silver.dim_town"):  # CC-BY 4.0 sources
    spark.sql(f"SET TAG ON TABLE {C}.{t} license = `CC-BY-4.0`")
spark.sql(f"GRANT USE CATALOG ON CATALOG {C} TO `{sp}`")
spark.sql(f"GRANT USE SCHEMA, SELECT ON SCHEMA {C}.gold TO `{sp}`")

# COMMAND ----------

# Lakebase: the synced tables belong to the deployer; the app's Postgres role reads them.
ep = w.postgres.get_endpoint(name=p["endpoint"])
pw = w.postgres.generate_database_credential(endpoint=ep.name).token
with psycopg.connect(host=ep.status.hosts.host, dbname="databricks_postgres", user=w.current_user.me().user_name,
                     password=pw, sslmode="require", autocommit=True) as c:
    c.execute(f'GRANT USAGE ON SCHEMA gold TO "{sp}"')
    for t in ("location_weather_summary_synced", "advisories_synced"):
        c.execute(f'GRANT SELECT ON gold.{t} TO "{sp}"')

# COMMAND ----------

# Genie space: genie_space.yml -> API format, table names qualified with the target catalog.
g = yaml.safe_load(open("genie_space.yml"))
q = lambda s: re.sub(r"\b(bronze|silver|gold)\.", rf"{C}.\1.", s)
lines = lambda s: s.splitlines(keepends=True)
def ided(kind, items):  # stable ids, ascending so the API keeps this order
    ids = sorted(hashlib.md5(f"{kind}|{i}|{json.dumps(x)}".encode()).hexdigest() for i, x in enumerate(items))
    return [{"id": i, **x} for i, x in zip(ids, items)]
full, tables = {n.split(".")[1]: f"{C}.{n}" for n in g["tables"]}, []
for n, t in sorted(g["tables"].items()):
    cols = {c: {"column_name": c, "exclude": True} for c in t.get("hidden", [])}
    for c, syn in t.get("indexed", {}).items():
        cols[c] = {"column_name": c, **({"synonyms": syn} if syn else {}),
                   "enable_format_assistance": True, "enable_entity_matching": True}
    tables.append({"identifier": f"{C}.{n}", "description": [t["description"]], "column_configs": [cols[k] for k in sorted(cols)]})
side = lambda j, k: {"identifier": full[j["join"].split("=")[k].strip().split(".")[0]]}
joins = [{"left": side(j, 0), "right": side(j, 1), "sql": [j["join"], "--rt=FROM_RELATIONSHIP_TYPE_MANY_TO_ONE--"],
          "comment": [j["title"]], "instruction": [j["use"]]} for j in g["joins"]]
bench = [{"question": [b["q"]], "answer": [{"format": "SQL", "content": lines(q(b["sql"]))}],
          **({"evaluation_note": [b["note"]]} if "note" in b else {})} for b in g["benchmarks"]]
space = {"version": 2, "config": {"sample_questions": ided("s", [{"question": [s]} for s in g["sample_questions"]])},
         "data_sources": {"tables": tables},
         "instructions": {"text_instructions": ided("t", [{"content": lines(g["text_instructions"])}]),
                          "example_question_sqls": ided("e", [{"question": [k], "sql": lines(q(v))} for k, v in g["sql_examples"].items()]),
                          "join_specs": ided("j", joins),
                          "sql_snippets": {"filters": ided("f", [{"sql": [v], "display_name": k} for k, v in g["filters"].items()])}},
         "benchmarks": {"questions": ided("b", bench)}}
body = {"title": p["genie_title"], "description": g["description"], "warehouse_id": p["warehouse_id"],
        "serialized_space": json.dumps(space)}
spaces, tok = [], None
while True:  # update the space with this title (one per target), or create it
    r = w.api_client.do("GET", "/api/2.0/genie/spaces", query={"page_size": 100, **({"page_token": tok} if tok else {})})
    spaces, tok = spaces + r.get("spaces", []), r.get("next_page_token")
    if not tok:
        break
sid = next((s["space_id"] for s in spaces if s["title"] == p["genie_title"]), None)
if sid:
    w.api_client.do("PATCH", f"/api/2.0/genie/spaces/{sid}", body=body)
else:
    sid = w.api_client.do("POST", "/api/2.0/genie/spaces", body=body)["space_id"]
dbutils.notebook.exit(json.dumps({"app_sp": sp, "genie_space_id": sid, "benchmarks": len(bench)}))
