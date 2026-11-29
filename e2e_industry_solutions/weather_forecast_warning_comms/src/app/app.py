"""Citizen app (Dash): country map, days 1-3 counters and advisory per town, language and persona;
feedback form. Reads Lakebase synced tables, writes its own schema; service-principal OAuth, no secrets."""
import os

import psycopg
from dash import Dash, Input, Output, State, dcc, html, no_update
from databricks.sdk import WorkspaceClient
from psycopg.rows import dict_row

from maps import NAMES, T, blank, hazards, town_map

w = WorkspaceClient()
SCHEMA = os.environ.get("PG_SCHEMA", "gold")
SUMMARY, ADVICE = f"{SCHEMA}.location_weather_summary_synced", f"{SCHEMA}.advisories_synced"
USERS = ["citizen", "farmer", "municipality"]
OBSERVED = T["en"]["observed"]  # stored values stay in English; labels follow the language


def connect():
    """New connection with a fresh OAuth token (tokens last about an hour)."""
    cred = w.postgres.generate_database_credential(endpoint=os.environ["LAKEBASE_ENDPOINT"])
    return psycopg.connect(host=os.environ["PGHOST"], dbname=os.environ["PGDATABASE"],
                           user=os.environ["PGUSER"], port=os.environ.get("PGPORT", "5432"),
                           password=cred.token, sslmode="require", autocommit=True,
                           row_factory=dict_row)


def query(sql, params=()):
    with connect() as c:
        return c.execute(sql, params).fetchall()


with connect() as c:  # the service principal creates (and owns) its schema
    c.execute("CREATE SCHEMA IF NOT EXISTS app")
    c.execute("""CREATE TABLE IF NOT EXISTS app.citizen_feedback (
        id BIGSERIAL PRIMARY KEY, town_id BIGINT, town TEXT, cell_id TEXT, run_date DATE,
        observed TEXT, rating SMALLINT CHECK (rating BETWEEN 1 AND 5), comment TEXT,
        language TEXT, user_type TEXT, created_at TIMESTAMPTZ DEFAULT now())""")

TOWNS = query(f"SELECT DISTINCT town_id, town, country, cell_id FROM {ADVICE} ORDER BY country, town")
BY_ID = {t["town_id"]: t for t in TOWNS}

app = Dash(__name__, title="Weather warnings")  # assets/style.css: phone frame, light/dark themes


def field(key, control):
    """A control with its title above it; relabel() sets the title in the chosen language."""
    return html.Div([html.Label(id=f"l_{key}"), control], className="field")


def opts(labels, values):
    return [{"label": label, "value": v} for label, v in zip(labels, values)]


countries = sorted({t["country"] for t in TOWNS}, key=NAMES.get)
app.layout = html.Div(id="root", className="page light", children=html.Div(className="phone", children=html.Div(
    className="screen", children=[
        html.H3(id="title"),
        html.Div(className="two", children=[
            field("lang", dcc.Dropdown(id="lang", value="es", clearable=False,
                                       options=opts(["Español", "English"], ["es", "en"]))),
            field("mode", dcc.RadioItems(id="theme", value="light", inline=True, className="theme"))]),
        html.Hr(),
        html.Div(className="two", children=[
            html.Div([field("country", dcc.Dropdown(id="country")), field("town", dcc.Dropdown(id="town", options=[])),
                      field("user", dcc.Dropdown(id="user", value="citizen", clearable=False))]),
            dcc.Graph(id="map", config={"displayModeBar": False}, style={"height": "190px"})]),
        html.Div(id="counters", className="counters"),
        html.Div(id="advisory", className="card"),
        html.Div(className="card", children=[
            html.H4(id="fb"), dcc.Dropdown(id="observed", value=OBSERVED[0], clearable=False),
            dcc.RadioItems(id="rating", value=4, inline=True, className="rating",
                           options=[{"label": f" {i}", "value": i} for i in range(1, 6)]),
            dcc.Textarea(id="comment", className="comment"), html.Button(id="send"), html.Span(id="sent")])])))


@app.callback(Output("title", "children"), Output("l_lang", "children"), Output("l_mode", "children"),
              Output("theme", "options"), Output("l_country", "children"), Output("country", "options"),
              Output("country", "placeholder"), Output("l_town", "children"), Output("town", "placeholder"),
              Output("l_user", "children"), Output("user", "options"), Output("fb", "children"),
              Output("observed", "options"), Output("comment", "placeholder"), Output("send", "children"),
              Input("lang", "value"))
def relabel(lang):
    """Every label, placeholder and option in the selected language only."""
    L = T[lang]
    names = opts([L["names"].get(c, NAMES[c]) for c in countries], countries)
    return (L["title"], L["lang"], L["mode"], opts(L["modes"], ["light", "dark"]), L["country"], names,
            L["country"], L["town"], L["town"], L["user"], opts(L["users"], USERS), L["fb"],
            opts(L["observed"], OBSERVED), L["comment"], L["send"])


@app.callback(Output("root", "className"), Input("theme", "value"))
def set_theme(theme):
    return f"page {theme}"


@app.callback(Output("town", "options"), Output("town", "value"), Input("country", "value"))
def towns_for(country):
    """Towns of the chosen country; the town resets whenever the country changes."""
    return [{"label": t["town"], "value": t["town_id"]} for t in TOWNS if t["country"] == country], None


@app.callback(Output("map", "figure"), Output("counters", "children"), Output("advisory", "children"),
              Input("country", "value"), Input("town", "value"), Input("lang", "value"),
              Input("user", "value"), Input("theme", "value"))
def show(country, town_id, lang, user, theme):
    L = T[lang]
    pts = query(f"""SELECT a.town_id, a.town, a.warnings, s.lat, s.lon FROM {ADVICE} a JOIN {SUMMARY} s
        ON s.cell_id = a.cell_id WHERE a.country = %s AND a.language = 'es' AND a.user_type = 'citizen'""",
                (country,)) if country else []
    geo = town_map(pts, country, town_id, theme) if pts else blank(theme)
    rows = query(f"SELECT * FROM {ADVICE} WHERE town_id = %s AND language = %s AND user_type = %s",
                 (town_id, lang, user)) if town_id else []
    if not rows:
        return geo, [], html.P(L["none"] if town_id else L["pick"])
    a = rows[0]
    s = query(f"SELECT daily_series FROM {SUMMARY} WHERE cell_id = %s", (a["cell_id"],))
    days = [d for d in (s[0]["daily_series"] if s else []) if d["date"] >= str(a["run_date"])][:3]  # days 1-3
    lo, hi = min((d["tmin"] for d in days), default=None), max((d["tmax"] for d in days), default=None)
    warn = a["warnings"] != "none"
    tiles = [(L["type"], f"⚑ {L['warn']}: {hazards(a['warnings'], lang)}" if warn else f"⚑ {L['calm']}"),
             (L["tmin"], f"{lo:.0f} °C" if lo is not None else "-"), (L["tmax"], f"{hi:.0f} °C" if hi is not None else "-"),
             (L["rain"], f"{a['rain_3d_max_mm']:.0f} mm")]
    counters = [html.Div([html.Small(k), html.B(v)], className="counter" + ((" warn" if warn else " calm") if i == 0 else ""))
                for i, (k, v) in enumerate(tiles)]
    outlook = L["nothing"] if a["outlook"] == "none" else hazards(a["outlook"], lang)
    text = a["advisory_text"] if a["numbers_ok"] else L["withheld"]
    return geo, counters, [html.Small(f"{L['outlook']}: {outlook} | ENSO {a['enso_phase']} ({a['enso_anomaly']:+.2f})"),
                           html.P(text)]


@app.callback(Output("sent", "children"), Output("comment", "value"), Output("rating", "value"),
              Output("observed", "value"), Input("send", "n_clicks"), State("town", "value"),
              State("lang", "value"), State("user", "value"), State("observed", "value"),
              State("rating", "value"), State("comment", "value"), prevent_initial_call=True)
def send(_, town_id, lang, user, observed, rating, comment):
    t = BY_ID.get(town_id)
    if t is None:
        return T[lang]["first"], no_update, no_update, no_update
    run = query(f"SELECT max(run_date) AS d FROM {ADVICE} WHERE town_id = %s", (town_id,))[0]["d"]
    with connect() as c:
        c.execute("""INSERT INTO app.citizen_feedback (town_id, town, cell_id, run_date, observed,
                     rating, comment, language, user_type) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                  (town_id, t["town"], t["cell_id"], run, observed, rating, (comment or "")[:500], lang, user))
    return T[lang]["thanks"], "", 4, OBSERVED[0]  # clear the form


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("DATABRICKS_APP_PORT", "8000")))
