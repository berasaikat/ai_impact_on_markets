"""Shared chart defaults for the paper-coloured Streamlit theme."""

INK = "#292B23"
PAPER = "#F8F5EB"
PINE = "#345B48"
RUST = "#97482E"
RULE = "#D6D1C1"
COLORS = [PINE, "#496578", "#946124", "#80566C", "#427873", RUST, "#706B3B"]
EVENT_COLORS = {
    "model_release": "#A8B397",
    "earnings": "#CC8C6F",
    "partnership": "#DBC086",
    "regulatory": "#A2B4B5",
    "hardware": "#C4AC98",
    "market": "#C9BC97",
}
CHART = dict(
    template="plotly_white",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    colorway=COLORS,
    font=dict(family="Geist, Arial, sans-serif", size=12, color=INK),
    hoverlabel=dict(bgcolor=PAPER, bordercolor=RULE, font_color=INK),
)
