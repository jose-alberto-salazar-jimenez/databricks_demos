"""App figures. Map: towns as dots, the selected town as a flag with its name (orange = days 1-3
warning, blue = none; Plotly's built-in outlines, no token). Chart: 13 days. Both follow the theme."""
import plotly.graph_objects as go

WARN, CALM = "#f28c28", "#1f6feb"
THEMES = {"light": ("#f2f4f7", "#dbe7f3", "#9aa7b4"), "dark": ("#1c232d", "#0d1117", "#55606b")}


def styled(fig, theme):
    """Light/dark template, transparent so the card shows through."""
    return fig.update_layout(template="plotly_dark" if theme == "dark" else "plotly_white",
                             paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
                             margin={"t": 40, "l": 30, "r": 30, "b": 30}, xaxis={"tickformat": "%d %b"},
                             legend={"orientation": "h", "x": 0, "y": 1.02, "yanchor": "bottom"})


def blank(theme):
    return styled(go.Figure(), theme).update_xaxes(visible=False).update_yaxes(visible=False)


def day_chart(days, theme):
    """days: date, tmax, tmin, rain_mm per day (gold daily_series)."""
    x = [d["date"] for d in days]
    fig = go.Figure([
        go.Bar(x=x, y=[d["rain_mm"] for d in days], name="Rain mm", yaxis="y2", opacity=0.4),
        go.Scatter(x=x, y=[d["tmax"] for d in days], name="Max C"),
        go.Scatter(x=x, y=[d["tmin"] for d in days], name="Min C")])
    fig.update_layout(yaxis={"title": "C"}, yaxis2={"title": "mm", "overlaying": "y", "side": "right"})
    return styled(fig, theme)


def town_map(points, country, town_id, theme):
    """points: town_id, town, warnings, lat, lon for every town of the country (cell centres)."""
    land, ocean, line = THEMES.get(theme, THEMES["light"])
    color = [WARN if p["warnings"] != "none" else CALM for p in points]
    sel = [(p, c) for p, c in zip(points, color) if p["town_id"] == town_id]
    fig = go.Figure([
        go.Choropleth(locations=[country], z=[1], showscale=False, hoverinfo="skip",
                      colorscale=[[0, line], [1, line]], marker={"opacity": 0.3}),
        go.Scattergeo(lat=[p["lat"] for p in points], lon=[p["lon"] for p in points], mode="markers",
                      marker={"size": 6, "color": color}, text=[p["town"] for p in points], hoverinfo="text"),
        go.Scattergeo(lat=[p["lat"] for p, _ in sel], lon=[p["lon"] for p, _ in sel], mode="markers+text",
                      marker={"size": 12, "color": [c for _, c in sel]}, text=[f"<b>⚑ {p['town']}</b>" for p, _ in sel],
                      textposition="top right", textfont={"size": 15, "color": [c for _, c in sel]}, hoverinfo="skip")])
    fig.update_geos(fitbounds="locations", resolution=50, showcountries=True, countrycolor=line,
                    showland=True, landcolor=land, showocean=True, oceancolor=ocean, showlakes=False,
                    bgcolor="rgba(0,0,0,0)", projection_type="mercator")
    return fig.update_layout(margin={"t": 0, "l": 0, "r": 0, "b": 0}, showlegend=False,
                             paper_bgcolor="rgba(0,0,0,0)")
