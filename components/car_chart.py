# components/car_chart.py
"""
Cumulative abnormal return (CAR) chart with confidence intervals
and bar chart for CAAR comparisons.
"""

from typing import List, Optional

import pandas as pd
import plotly.graph_objects as go

from components.theme import CHART, COLORS, PINE, RULE, RUST


def car_chart(
    car_df: pd.DataFrame,
    ci_df: pd.DataFrame,
    event_label: str = "",
    show_individual: bool = False,
    individual_cars: Optional[List[pd.Series]] = None,
    comparison: Optional[pd.Series] = None,
) -> go.Figure:
    """Show the basket band and average alongside an optional ticker CAR."""
    mean = car_df.set_index("day_offset")["CAAR"].sort_index()
    fig = go.Figure()
    if not ci_df.empty and ci_df["CI_upper"].notna().any():
        band = ci_df.set_index("day_offset").reindex(mean.index)
        fig.add_scatter(x=mean.index, y=band.CI_upper, mode="lines", line_width=0,
                        showlegend=False, hoverinfo="skip")
        fig.add_scatter(x=mean.index, y=band.CI_lower, mode="lines", line_width=0,
                        fill="tonexty", fillcolor="rgba(52,91,72,.12)",
                        name="95% CI", hoverinfo="skip", legendrank=4)

    if show_individual and individual_cars:
        for i, series in enumerate(individual_cars):
            fig.add_scatter(x=series.index, y=series, mode="lines", name=str(series.name),
                            line=dict(width=1.2, color=COLORS[i % len(COLORS)], dash="dot"),
                            opacity=.55, showlegend=False, hovertemplate="%{y:+.2%}")

    compare = comparison is not None
    fig.add_scatter(x=mean.index, y=mean, mode="lines+markers", name="Basket average",
                    line=dict(color=RUST if compare else PINE, width=2.2,
                              dash="dash" if compare else "solid"),
                    marker_size=4, hovertemplate="%{y:+.2%}", legendrank=2)
    if compare:
        fig.add_scatter(x=mean.index, y=comparison.reindex(mean.index), name=str(comparison.name),
                        mode="lines+markers", line=dict(width=2.6, color=PINE),
                        marker_size=5, hovertemplate="%{y:+.2%}", legendrank=1)

    fig.add_vline(x=0, line_dash="dot", line_color="#706B5A", line_width=1.5)
    fig.add_hline(y=0, line_color="#B4AD99", line_width=1, layer="below")
    ticks = sorted({mean.index[0], 0, mean.index[-1]} |
                   {d for d in mean.index if d % 5 == 0 and abs(d) < mean.index[-1] - 2})
    fig.update_layout(
        **CHART, height=355, hovermode="x unified",
        title=dict(text=event_label, font_size=15) if event_label else None,
        margin=dict(l=0, r=12, t=55 if event_label else 12, b=10),
        legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0),
    )
    fig.update_xaxes(tickmode="array", tickvals=ticks, showgrid=False, zeroline=False,
                     ticktext=["Event" if d == 0 else f"{d:+d}" for d in ticks])
    fig.update_yaxes(tickformat=".1%", gridcolor=RULE, zeroline=False)
    return fig


def caar_bar_chart(event_cars: dict, title: str = "CAAR by Event") -> go.Figure:
    """
    Bar chart comparing CAAR at day +5 (or final day) across multiple events.

    Parameters
    ----------
    event_cars : dict[str, float]
        Dictionary mapping event label -> CAAR value (fractional, e.g., 0.05 = 5%).
    title : str, default='CAAR by Event'
        Chart title.

    Returns
    -------
    go.Figure
        Plotly figure.
    """
    if not event_cars:
        fig = go.Figure()
        fig.update_layout(title="No CAAR data available")
        return fig

    # Sort by value descending
    sorted_items = sorted(event_cars.items(), key=lambda x: x[1], reverse=True)
    labels = [item[0] for item in sorted_items]
    values = [item[1] for item in sorted_items]

    # Define bar colors: positive green, negative red
    colors = ["#345B48" if v >= 0 else "#97482E" for v in values]

    fig = go.Figure(
        go.Bar(x=labels, y=values, marker_color=colors, text=[f"{v:.2%}" for v in values], textposition="outside")
    )

    fig.update_layout(
        title=dict(text=title, font=dict(size=15)),
        **CHART,
        margin=dict(l=40, r=40, t=60, b=80),
        xaxis_title="Event",
        yaxis_title="CAAR (t=+5)",
        yaxis_tickformat=".1%",
        showlegend=False,
    )

    fig.update_xaxes(showgrid=True, gridcolor=RULE, tickangle=45)
    fig.update_yaxes(showgrid=True, gridcolor=RULE)

    return fig