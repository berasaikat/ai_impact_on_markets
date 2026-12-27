"""Plotly views of the current option chain and historical realised volatility."""
from datetime import date

import numpy as np
import pandas as pd
import plotly.graph_objects as go

from components.theme import CHART, INK, PAPER, PINE, RULE, RUST

IV_COLORS = [
    [0, "#2C5145"], [.28, "#7C9983"], [.52, "#CFCA9D"],
    [.75, "#D5A36E"], [1, "#984D34"],
]


def atm_quote(matrix, expiry, spot):
    """Nearest quoted strike and IV. Never take a value from an interpolated grid."""
    if not np.isfinite(spot) or expiry not in matrix:
        return np.nan, np.nan
    quotes = matrix[expiry].dropna()
    if quotes.empty:
        return np.nan, np.nan
    strike = quotes.index[np.abs(quotes.index - spot).argmin()]
    return float(strike), float(quotes.loc[strike])


def days_to_expiry(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return (pd.Timestamp(value).date() - date.today()).days


def iv_surface_3d(iv_surface_df, ticker="", colorscale=None, *, selected=None):
    """Strike × calendar days to expiry, with the selected expiry outlined."""
    fig = go.Figure()
    fig.update_layout(**CHART, height=410, margin=dict(l=0, r=5, t=5, b=0))
    if iv_surface_df.empty:
        return fig
    # Fill internal gaps between quoted strikes for drawing only. Do not
    # extrapolate past an expiry's last quote or fill missing expiries.
    grid = iv_surface_df.sort_index().interpolate(method="index", limit_area="inside")
    days = [days_to_expiry(col) for col in grid]
    fig.add_surface(
        x=grid.index, y=days, z=grid.values.T,
        colorscale=IV_COLORS if colorscale is None else colorscale,
        colorbar=dict(title="IV", tickformat=".0%", thickness=10, len=.72, outlinewidth=0),
        lighting=dict(ambient=.83, diffuse=.55, specular=.08),
        hovertemplate="Strike $%{x:,.2f}<br>%{y} days to expiry<br>IV %{z:.2%}<extra></extra>",
    )
    if grid.notna().any().any():
        mean = float(np.nanmean(iv_surface_df.values))
        fig.add_surface(
            x=[grid.index.min(), grid.index.max()], y=[min(days), max(days)],
            z=[[mean, mean], [mean, mean]], showscale=False, opacity=.16,
            colorscale=[[0, "#8E8A72"], [1, "#8E8A72"]], hoverinfo="skip",
        )
    if selected in grid:
        row = grid[selected].dropna()
        fig.add_scatter3d(
            x=row.index, y=[days_to_expiry(selected)] * len(row), z=row,
            mode="lines", line=dict(color=INK, width=6), showlegend=False,
            hovertemplate=str(selected) + "<br>Strike $%{x:,.2f}<br>IV %{z:.2%}<extra></extra>",
        )
    axis = dict(backgroundcolor=PAPER, gridcolor=RULE, showbackground=True, zeroline=False)
    fig.update_layout(
        uirevision=ticker,
        scene=dict(
            xaxis=dict(**axis, title="Strike", tickprefix="$", nticks=6),
            yaxis=dict(**axis, title="Days to expiry", nticks=5),
            zaxis=dict(**axis, title="IV", tickformat=".0%", nticks=5),
            camera=dict(eye=dict(x=1.55, y=-1.85, z=1.16), center=dict(z=-.08)),
            aspectratio=dict(x=1.5, y=1, z=.8),
        ),
    )
    return fig


def iv_smile(iv_matrix_df, expiry, ticker="", *, spot=np.nan):
    """Use the same observed strike and spot as the selected expiry metrics."""
    fig = go.Figure()
    fig.update_layout(**CHART, height=365, margin=dict(l=0, r=12, t=34, b=0),
                      hovermode="closest", showlegend=False)
    if expiry not in iv_matrix_df:
        return fig
    series = iv_matrix_df[expiry].dropna().sort_index()
    fig.add_scatter(
        x=series.index, y=series, mode="lines+markers", line=dict(color=PINE, width=2.4),
        marker_size=5, name=f"{ticker} · {expiry}",
        hovertemplate="Strike $%{x:,.2f}<br>IV %{y:.2%}<extra></extra>",
    )
    strike, iv = atm_quote(iv_matrix_df, expiry, spot)
    if np.isfinite(strike):
        fig.add_vline(x=strike, line_dash="dot", line_color=RUST, line_width=1.5,
                      annotation_text=f"ATM · ${strike:,.2f}", annotation_position="top",
                      annotation_font_color=RUST)
        fig.add_scatter(x=[strike], y=[iv], mode="markers", name="ATM",
                        marker=dict(color=RUST, size=11, line_color=PAPER, line_width=1.5),
                        hovertemplate="ATM $%{x:,.2f}<br>IV %{y:.2%}<extra></extra>")
    fig.update_xaxes(title="Strike", tickprefix="$", showgrid=False)
    fig.update_yaxes(tickformat=".0%", gridcolor=RULE, zeroline=False)
    return fig


def realised_chart(series, reference):
    fig = go.Figure()
    fig.add_scatter(x=series.index, y=series, name="Realised", mode="lines",
                    line=dict(color=PINE, width=2))
    if np.isfinite(reference):
        fig.add_scatter(x=series.index, y=np.full(len(series), reference),
                        name="Current ATM IV", mode="lines", line=dict(color=RUST, dash="dash"))
    fig.update_layout(**CHART, height=270, margin=dict(l=0, r=8, t=10, b=0),
                      hovermode="x unified", legend=dict(orientation="h", y=1.02, yanchor="bottom"))
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor=RULE, tickformat=".1%", zeroline=False)
    return fig


def ratio_chart(ratios, selected):
    """Use different textures for open interest and volume."""
    fig = go.Figure()
    for basis in ("Volume", "Open interest"):
        points = [(d, v) for d, (v, kind) in ratios.items() if kind == basis]
        if not points:
            continue
        fig.add_bar(
            x=[d for d, _ in points], y=[v for _, v in points], name=basis,
            marker_color=[PINE if d == selected else "#A8B397" for d, _ in points],
            marker_pattern_shape="/" if basis == "Open interest" else "",
            hovertemplate="%{x}<br>Put / call %{y:.2f}<extra>" + basis + "</extra>",
        )
    fig.add_hline(y=1, line_color=RUST, line_dash="dot", line_width=1.2)
    fig.update_layout(**CHART, height=270, margin=dict(l=0, r=8, t=10, b=0),
                      barmode="overlay", legend=dict(orientation="h", y=1.02, yanchor="bottom"))
    fig.update_xaxes(type="category", categoryorder="array", categoryarray=list(ratios),
                     tickvals=list(ratios), ticktext=[date.fromisoformat(d).strftime("%d %b") for d in ratios],
                     tickangle=-45, showgrid=False)
    fig.update_yaxes(gridcolor=RULE, rangemode="tozero")
    return fig
