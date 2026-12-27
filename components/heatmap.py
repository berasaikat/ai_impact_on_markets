"""Strata matrices for correlation, trailing stock returns and calendar returns."""
import numpy as np
import pandas as pd
import plotly.graph_objects as go

from components.theme import CHART, PINE, RULE, RUST

SCALE = [[0, RUST], [.25, "#D69A7A"], [.5, "#F0EADB"], [.75, "#A8B99D"], [1, PINE]]


def matrix_chart(frame, bound, *, correlation=False, title=None):
    """Keep the neutral colour at zero and leave missing observations blank."""
    dense = frame.shape[1] > 15
    fmt = ".2f" if correlation else "+.1%"
    hover = ".3f" if correlation else "+.2%"
    fig = go.Figure(go.Heatmap(
        x=list(frame.columns), y=frame.index.astype(str).tolist(), z=frame.to_numpy(),
        zmin=-bound, zmax=bound, colorscale=SCALE, xgap=2, ygap=2,
        texttemplate=None if dense else "%{z:" + fmt + "}", textfont_size=11,
        hovertemplate="%{y} · %{x}<br>%{z:" + hover + "}<extra></extra>", hoverongaps=False,
        colorbar=dict(orientation="h", thickness=8, len=.68, outlinewidth=0, y=-.04,
                      yanchor="top", tickformat=".1f" if correlation else ".0%"),
    ))
    height = max(300, min(730, len(frame) * (34 if correlation else 32) + 104))
    fig.update_layout(**CHART, title=title, height=height,
                      margin=dict(l=0, r=5, t=45 if title else 0, b=0))
    fig.update_xaxes(type="category", side="top", tickangle=-55 if correlation else 0,
                     showgrid=False, automargin=True, tickfont_size=11)
    fig.update_yaxes(type="category", autorange="reversed", showgrid=False, automargin=True)
    return fig


def correlation_heatmap(returns_df, title=None):
    return matrix_chart(returns_df.corr(), 1, correlation=True, title=title)


def sector_return_heatmap(returns_df, sector_map, periods=None):
    """Use the selected history as the outer limit for every trailing period."""
    end = returns_df.index.max()
    totals = {}
    for period in periods or ["1W", "1M", "3M", "6M", "YTD", "1Y"]:
        if period == "YTD":
            start = end.replace(month=1, day=1)
        else:
            unit = {"W": "weeks", "M": "months", "Y": "years"}[period[-1]]
            start = end - pd.DateOffset(**{unit: int(period[:-1])})
        totals[period] = np.expm1(returns_df.loc[start:].sum(min_count=1))
    symbols = sorted(returns_df, key=lambda s: (sector_map.get(s, ""), s))
    frame = pd.DataFrame(totals).loc[symbols]
    fig = matrix_chart(frame, .5)
    for i in range(1, len(symbols)):
        if sector_map.get(symbols[i]) != sector_map.get(symbols[i-1]):
            fig.add_hline(y=i-.5, line_color=RULE, line_width=3)
    return fig
