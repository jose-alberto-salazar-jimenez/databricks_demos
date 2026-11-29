"""App texts per language (the UI shows only the selected one) and the country map: towns as dots,
the selected town as a flag (orange = days 1-3 warning, blue = none; built-in outlines, no token)."""
import plotly.graph_objects as go

WARN, CALM = "#f28c28", "#1f6feb"
THEMES = {"light": ("#f2f4f7", "#dbe7f3", "#9aa7b4"), "dark": ("#1c232d", "#0d1117", "#55606b")}


NAMES = {"GTM": "Guatemala", "BLZ": "Belize", "SLV": "El Salvador", "HND": "Honduras", "NIC": "Nicaragua",
         "CRI": "Costa Rica", "PAN": "Panama"}
T = {"es": dict(title="Avisos meteorológicos", lang="Idioma", mode="Modo", modes=["Claro", "Oscuro"],
                country="País", town="Ciudad / pueblo", user="Perfil", users=["Residente", "Agricultor", "Municipio"],
                pick="Seleccione un país y una ciudad.", none="Aún no hay aviso para esta selección.",
                type="Aviso días 1-3", warn="Alerta", calm="Sin alerta", tmin="Mín. 3 días", tmax="Máx. 3 días",
                rain="Lluvia máx./día", outlook="Perspectiva días 4-7", nothing="nada notable",
                withheld="Aviso retenido: no pasó el control de cifras.", fb="¿Cómo estuvo el clima donde usted está?",
                observed=["Como se pronosticó", "Más lluvia", "Menos lluvia", "Más calor", "Más frío", "Más viento"],
                comment="Comentario (opcional)", send="Enviar", thanks="Gracias, comentario guardado.",
                first="Elija una ciudad primero.", names={"BLZ": "Belice", "PAN": "Panamá"},
                hazards={"heavy rain": "lluvia intensa", "extreme heat": "calor extremo", "strong wind": "viento fuerte"}),
     "en": dict(title="Weather advisories", lang="Language", mode="Display mode", modes=["Light", "Dark"],
                country="Country", town="City / town", user="Persona", users=["Resident", "Farmer", "Municipality"],
                pick="Select a country and a town.", none="No advisory for this selection yet.",
                type="Advisory days 1-3", warn="Warning", calm="No warning", tmin="Min, 3 days", tmax="Max, 3 days",
                rain="Max rain/day", outlook="Outlook days 4-7", nothing="nothing notable",
                withheld="Advisory withheld: it failed the numbers check.", fb="How was the weather where you are?",
                observed=["As forecast", "More rain", "Less rain", "Hotter", "Colder", "Windier"],
                comment="Comment (optional)", send="Send feedback", thanks="Thank you, feedback saved.",
                first="Pick a town first.", names={}, hazards={})}


def hazards(text, lang):
    """'heavy rain, strong wind' in the selected language."""
    return ", ".join(T[lang]["hazards"].get(h, h) for h in text.split(", "))


def blank(theme):
    """Empty map area in the theme colours (before a country is chosen)."""
    return go.Figure().update_layout(template="plotly_dark" if theme == "dark" else "plotly_white",
                                     paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                                     xaxis_visible=False, yaxis_visible=False)


def town_map(points, country, town_id, theme):
    """points: town_id, town, warnings, lat, lon for every town of the country (cell centres)."""
    land, ocean, line = THEMES.get(theme, THEMES["light"])
    color = [WARN if p["warnings"] != "none" else CALM for p in points]
    sel = [(p, c) for p, c in zip(points, color) if p["town_id"] == town_id]
    lons = [p["lon"] for p in points]  # label towards the map centre so it stays inside the frame
    x = (sel[0][0]["lon"] - min(lons)) / ((max(lons) - min(lons)) or 1) if sel else 0.5
    side = "top right" if x < 0.35 else "top left" if x > 0.65 else "top center"
    fig = go.Figure([
        go.Choropleth(locations=[country], z=[1], showscale=False, hoverinfo="skip",
                      colorscale=[[0, line], [1, line]], marker={"opacity": 0.3}),
        go.Scattergeo(lat=[p["lat"] for p in points], lon=[p["lon"] for p in points], mode="markers",
                      marker={"size": 6, "color": color, "opacity": 0.45}, text=[p["town"] for p in points], hoverinfo="text"),
        go.Scattergeo(lat=[p["lat"] for p, _ in sel], lon=[p["lon"] for p, _ in sel], mode="markers+text",
                      marker={"size": 12, "color": [c for _, c in sel], "line": {"width": 2, "color": "#fff"}},
                      text=[f"<b>⚑ {p['town']}</b>" for p, _ in sel], textposition=side,
                      textfont={"size": 12, "color": [c for _, c in sel]}, hoverinfo="skip")])
    fig.update_geos(fitbounds="locations", resolution=50, showcountries=True, countrycolor=line,
                    showland=True, landcolor=land, showocean=True, oceancolor=ocean, showlakes=False,
                    bgcolor="rgba(0,0,0,0)", projection_type="mercator")
    return fig.update_layout(margin={"t": 0, "l": 0, "r": 0, "b": 0}, showlegend=False,
                             paper_bgcolor="rgba(0,0,0,0)")
