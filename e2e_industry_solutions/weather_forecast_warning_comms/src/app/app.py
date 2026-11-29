"""Citizen app (Dash): warnings, outlook, 13-day chart and advisory per town, language and user type;
feedback form. Reads Lakebase synced tables, writes its own schema; service-principal OAuth, no secrets."""
import os

import plotly.graph_objects as go
import psycopg
from dash import Dash, Input, Output, State, dcc, html, no_update
from databricks.sdk import WorkspaceClient
from psycopg.rows import dict_row

w = WorkspaceClient()
SCHEMA = os.environ.get("PG_SCHEMA", "gold")
SUMMARY, ADVICE = f"{SCHEMA}.location_weather_summary_synced", f"{SCHEMA}.advisories_synced"
USERS = {"citizen": "Resident / Residente", "farmer": "Farmer / Agricultor",
         "municipality": "Municipality / Municipio"}
COUNTRY_NAMES = {"GTM": "Guatemala", "BLZ": "Belize", "SLV": "El Salvador", "HND": "Honduras",
                 "NIC": "Nicaragua", "CRI": "Costa Rica", "PAN": "Panama"}
OBSERVED = ["As forecast", "More rain", "Less rain", "Hotter", "Colder", "Windier"]
WITHHELD = {"es": "Aviso retenido: no pasó el control de cifras. Vea las alertas y valores arriba.",
            "en": "Advisory withheld: it failed the numbers check. See the warnings and values above."}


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


def field(label, control):
    """A filter with its title above it."""
    return html.Div([html.Label(label), control], className="field")


def styled(fig, theme):
    """Chart colours follow the light/dark theme; transparent so the card shows through."""
    return fig.update_layout(template="plotly_dark" if theme == "dark" else "plotly_white",
                             paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                             margin={"t": 40, "l": 30, "r": 30, "b": 30}, xaxis={"tickformat": "%d %b"},
                             legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom"})


countries = sorted({t["country"] for t in TOWNS}, key=lambda c: COUNTRY_NAMES.get(c, c))
app.layout = html.Div(id="root", className="page light", children=html.Div(className="phone", children=html.Div(
    className="screen", children=[
        html.Div(className="bar", children=[
            html.H3("Avisos preventivos / Weather advisories"),
            dcc.RadioItems(id="theme", value="light", inline=True, className="theme",
                           options=[{"label": "Light", "value": "light"}, {"label": "Dark", "value": "dark"}])]),
        html.Div(className="filters", children=[
            field("Country / País", dcc.Dropdown(id="country", placeholder="Select a country",
                  options=[{"label": COUNTRY_NAMES.get(c, c), "value": c} for c in countries])),
            field("Town / Ciudad", dcc.Dropdown(id="town", placeholder="Country first", options=[])),
            field("Language / Idioma", dcc.Dropdown(id="lang", value="es", clearable=False,
                  options=[{"label": "Español", "value": "es"}, {"label": "English", "value": "en"}])),
            field("Persona / Perfil", dcc.Dropdown(id="user", value="citizen", clearable=False,
                  options=[{"label": v, "value": k} for k, v in USERS.items()]))]),
        html.Div(className="card", children=[html.H4(id="warnings"), html.P(id="advisory"), html.Small(id="context")]),
        dcc.Graph(id="chart", config={"displayModeBar": False}, style={"height": "260px"}),
        html.Div(className="card", children=[
            html.H4("How was the weather where you are? / ¿Cómo estuvo el clima?"),
            dcc.Dropdown(id="observed", options=OBSERVED, value=OBSERVED[0], clearable=False),
            dcc.RadioItems(id="rating", value=4, inline=True, className="rating",
                           options=[{"label": f" {i}", "value": i} for i in range(1, 6)]),
            dcc.Textarea(id="comment", placeholder="Comment (optional)", className="comment"),
            html.Button("Send feedback / Enviar", id="send"),
            html.Span(id="sent")])])))


@app.callback(Output("root", "className"), Input("theme", "value"))
def set_theme(theme):
    return f"page {theme}"


@app.callback(Output("town", "options"), Output("town", "value"), Input("country", "value"))
def towns_for(country):
    """Towns of the chosen country; the town resets whenever the country changes."""
    return [{"label": t["town"], "value": t["town_id"]} for t in TOWNS if t["country"] == country], None


@app.callback(Output("warnings", "children"), Output("advisory", "children"),
              Output("context", "children"), Output("chart", "figure"),
              Input("town", "value"), Input("lang", "value"), Input("user", "value"), Input("theme", "value"))
def show(town_id, lang, user, theme):
    if not town_id:
        return "", "Select a country and a town. / Seleccione un país y una ciudad.", "", styled(go.Figure(), theme)
    rows = query(f"SELECT * FROM {ADVICE} WHERE town_id = %s AND language = %s AND user_type = %s",
                 (town_id, lang, user))
    if not rows:
        return "", "No advisory for this selection yet.", "", styled(go.Figure(), theme)
    a = rows[0]
    s = query(f"SELECT daily_series FROM {SUMMARY} WHERE cell_id = %s", (a["cell_id"],))
    days = s[0]["daily_series"] if s else []
    warn = ("No active warnings (days 1-3)" if a["warnings"] == "none"
            else f"Active warnings, days 1-3: {a['warnings']}")
    warn += " | Outlook days 4-7: " + ("nothing notable" if a["outlook"] == "none" else f"watch {a['outlook']}")
    text = a["advisory_text"] if a["numbers_ok"] else WITHHELD[lang]
    ctx = (f"Forecast run {a['run_date']} | days 1-3: rain up to {a['rain_3d_max_mm']} mm/day, apparent max "
           f"{a['heat_3d_max_c']} C, gusts {a['gust_3d_max_kmh']} km/h | days 4-7: {a['rain_4_7_max_mm']} mm, "
           f"{a['heat_4_7_max_c']} C, {a['gust_4_7_max_kmh']} km/h | ENSO: {a['enso_phase']} "
           f"(ONI {a['enso_anomaly']:+.2f})")
    x = [d["date"] for d in days]
    fig = go.Figure([
        go.Bar(x=x, y=[d["rain_mm"] for d in days], name="Rain mm", yaxis="y2", opacity=0.4),
        go.Scatter(x=x, y=[d["tmax"] for d in days], name="Max C"),
        go.Scatter(x=x, y=[d["tmin"] for d in days], name="Min C")])
    fig.update_layout(yaxis={"title": "C"}, yaxis2={"title": "mm", "overlaying": "y", "side": "right"})
    return warn, text, ctx, styled(fig, theme)


@app.callback(Output("sent", "children"), Output("comment", "value"), Output("rating", "value"),
              Output("observed", "value"), Input("send", "n_clicks"), State("town", "value"),
              State("lang", "value"), State("user", "value"), State("observed", "value"),
              State("rating", "value"), State("comment", "value"), prevent_initial_call=True)
def send(_, town_id, lang, user, observed, rating, comment):
    t = BY_ID.get(town_id)
    if t is None:
        return "Pick a town first.", no_update, no_update, no_update
    run = query(f"SELECT max(run_date) AS d FROM {ADVICE} WHERE town_id = %s", (town_id,))[0]["d"]
    with connect() as c:
        c.execute("""INSERT INTO app.citizen_feedback (town_id, town, cell_id, run_date, observed,
                     rating, comment, language, user_type) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                  (town_id, t["town"], t["cell_id"], run, observed, rating, (comment or "")[:500], lang, user))
    return "Thank you, feedback saved. / Gracias, comentario guardado.", "", 4, OBSERVED[0]  # clear the form


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("DATABRICKS_APP_PORT", "8000")))
