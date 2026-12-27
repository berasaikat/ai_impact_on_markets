# components/candlestick.py
"""
Annotated candlestick chart with event markers and volume subplot.
"""

from typing import List, Optional, Tuple

import pandas as pd
import plotly.graph_objects as go

from plotly.subplots import make_subplots

from components.theme import CHART, EVENT_COLORS, INK, PINE, RULE, RUST


PRICE_PERIODS = ("1M", "3M", "6M", "YTD", "1Y", "All")


def price_window(frame: pd.DataFrame, period: str) -> pd.DataFrame:
    """Limit the chart to a trailing period ending at the last available close."""
    if frame.empty or period == "All":
        return frame
    end = frame.index.max()
    if period == "YTD":
        start = end.replace(month=1, day=1)
    else:
        months = {"1M": 1, "3M": 3, "6M": 6, "1Y": 12}
        start = end - pd.DateOffset(months=months[period])
    return frame.loc[frame.index >= start]


def add_event_markers(fig, events, *, volume=False):
    """Batch the lines so Plotly only validates the full set of shapes once."""
    shapes = list(fig.layout.shapes)
    for event in events:
        day = event["date"]
        color = EVENT_COLORS.get(event.get("category"), RULE)
        for axis in ("", "2") if volume else ("",):
            shapes.append(dict(type="line", x0=day, x1=day, xref=f"x{axis}",
                               y0=0, y1=1, yref=f"y{axis} domain",
                               line=dict(dash="dot", color=color, width=1)))
        if len(events) <= 3:
            fig.add_annotation(x=day, y=1, yref="paper", text=event.get("label", ""),
                               showarrow=False, font=dict(size=10, color=INK))
    fig.layout.shapes = shapes


def annotated_candlestick(
    ohlcv_df: pd.DataFrame,
    events: Optional[List[dict]] = None,
    ticker: str = "",
    add_volume: bool = True,
    highlight_window: Optional[Tuple[str, str]] = None,
) -> go.Figure:
    """
    Build an annotated candlestick chart with vertical event lines and volume subplot.

    Parameters
    ----------
    ohlcv_df : pd.DataFrame
        DataFrame with columns: Open, High, Low, Close, Volume.
        Must have a DatetimeIndex.
    events : list[dict] | None, default=None
        List of event dicts with keys: date (str YYYY-MM-DD), label (str), category (str).
    ticker : str, default=''
        Ticker symbol for chart title.
    add_volume : bool, default=True
        Whether to include a volume subplot below the candlesticks.
    highlight_window : tuple[str, str] | None, default=None
        (start_date, end_date) to shade as a vertical rectangle.

    Returns
    -------
    go.Figure
        Plotly figure ready for st.plotly_chart.
    """
    # Prepare data
    df = ohlcv_df.copy()
    if df.empty:
        fig = go.Figure()
        fig.update_layout(title=f"{ticker} - No Data Available")
        return fig

    # Ensure index is datetime
    if not isinstance(df.index, pd.DatetimeIndex):
        df.index = pd.to_datetime(df.index)

    # Define color for volume bars: green if close >= open, else red
    volume_color = [
        PINE if close >= open_ else RUST
        for close, open_ in zip(df["Close"], df["Open"])
    ]

    # Create subplots
    if add_volume:
        fig = make_subplots(
            rows=2,
            cols=1,
            shared_xaxes=True,
            vertical_spacing=0.05,
            row_heights=[0.75, 0.25],
        )
        # Candlestick trace
        fig.add_trace(
            go.Candlestick(
                x=df.index,
                open=df["Open"],
                high=df["High"],
                low=df["Low"],
                close=df["Close"],
                name="Price",
            ),
            row=1,
            col=1,
        )
        # Volume trace
        fig.add_trace(
            go.Bar(
                x=df.index,
                y=df["Volume"],
                name="Volume",
                marker_color=volume_color,
                opacity=0.6,
            ),
            row=2,
            col=1,
        )
    else:
        fig = go.Figure()
        fig.add_trace(
            go.Candlestick(
                x=df.index,
                open=df["Open"],
                high=df["High"],
                low=df["Low"],
                close=df["Close"],
                name="Price",
            )
        )

    fig.update_traces(selector=dict(type="candlestick"),
                      increasing_line_color=PINE, decreasing_line_color=RUST)
    fig.update_xaxes(rangeslider_visible=False)
    # Title
    title_text = f"{ticker} - Price & Volume" if add_volume else f"{ticker} - Price"
    fig.update_layout(
        title=dict(text=title_text, font=dict(size=15)),
        **CHART,
        margin=dict(l=40, r=40, t=60, b=40),
        hovermode="x unified",
    )

    fig.update_xaxes(showgrid=True, gridcolor=RULE)
    fig.update_yaxes(showgrid=True, gridcolor=RULE)

    # Highlight window (vertical rectangle)
    if highlight_window is not None:
        start, end = highlight_window
        fig.add_vrect(
            x0=start,
            x1=end,
            fillcolor="rgba(255,255,100,0.07)",
            line_width=0,
            layer="below",
        )

    if events:
        start, end = df.index.min(), df.index.max()
        visible = [e for e in events if e.get("date") and start <= pd.Timestamp(e["date"]) <= end]
        add_event_markers(fig, visible, volume=add_volume)

    return fig
