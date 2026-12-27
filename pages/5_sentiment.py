# pages/5_sentiment.py
"""
Sentiment Overlay page: VADER news sentiment vs stock price overlay,
lag correlation analysis, NLP-detected AI events, and headline browser.
"""

import logging
import traceback
from typing import Dict, List

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from config import (
    AI_KEYWORDS,
    AI_TICKERS,
    CACHE_TTL_SECONDS,
    DEFAULT_START_DATE,
    NEWS_API_KEY,
    SENTIMENT_LAG_RANGE,
    SENTIMENT_THRESHOLD,
)
from data.news_loader import fetch_headlines
from data.stock_loader import fetch_ohlcv
from features.sentiment import (
    daily_sentiment,
    detect_ai_events_nlp,
    score_headlines,
    sentiment_price_corr,
)
from utils.formatting import fmt_dollar, fmt_ratio

logger = logging.getLogger(__name__)

# ── Page config (must be first Streamlit call) ──────────────────────────────
st.set_page_config(page_title="Sentiment Overlay", layout="wide")

# ── Read global session state ────────────────────────────────────────────────
start_date = st.session_state.get(
    "start_date", pd.Timestamp(DEFAULT_START_DATE).date()
)
end_date = st.session_state.get("end_date", pd.Timestamp.today().date())
basket = st.session_state.get("basket", "AI Pure-Play")  # global state read

start_str = pd.Timestamp(start_date).strftime("%Y-%m-%d")
end_str = pd.Timestamp(end_date).strftime("%Y-%m-%d")

# ── Page-local sidebar controls ──────────────────────────────────────────────
selected_ticker = st.sidebar.selectbox(
    "Ticker",
    options=AI_TICKERS,
    index=0,
)

default_query = "NVIDIA AI chip OR ChatGPT OR LLM OR artificial intelligence"
news_query = st.sidebar.text_input(
    "News query",
    value=default_query,
)

lag_min, lag_max = SENTIMENT_LAG_RANGE
selected_lag = st.sidebar.slider(
    "Sentiment lag (days)",
    min_value=lag_min,
    max_value=lag_max,
    value=0,
    help="0 = same day; positive = sentiment leads price.",
)

show_nlp_events = st.sidebar.checkbox(
    "Show NLP-detected events",
    value=True,
)


# ── Cached data loaders ──────────────────────────────────────────────────────
@st.cache_data(ttl=CACHE_TTL_SECONDS)
def load_price_series(ticker: str, start: str, end: str) -> pd.Series:
    """Fetch Close price series for a single ticker."""
    ohlcv = fetch_ohlcv([ticker], start, end)
    df = ohlcv.get(ticker, pd.DataFrame())
    if df.empty or "Close" not in df.columns:
        return pd.Series(dtype=float, name=ticker)
    s = df["Close"].dropna().copy()
    if isinstance(s.index, pd.DatetimeIndex) and s.index.tz is not None:
        s.index = s.index.tz_localize(None)
    s.index = pd.to_datetime(s.index).normalize()
    s = s.sort_index()
    s.name = ticker
    return s


@st.cache_data(ttl=CACHE_TTL_SECONDS)
def load_headlines(query: str, from_date: str, to_date: str) -> pd.DataFrame:
    """Fetch news headlines and ensure publishedAt is available as a column."""
    df = fetch_headlines(query, from_date, to_date, page_size=100)
    if df.empty:
        return df
    df = df.copy()
    if "publishedAt" not in df.columns and df.index.name == "publishedAt":
        df = df.reset_index()
    return df


# ── Helpers ──────────────────────────────────────────────────────────────────
def _color_sentiment(val) -> str:
    """Return CSS text color for positive/negative VADER compound scores."""
    if pd.isna(val):
        return ""
    if val >= 0.05:
        return "color: #2ECC71;"
    if val <= -0.05:
        return "color: #E74C3C;"
    return "color: #BDC3C7;"


def _lag_bar_colors(corrs: Dict[int, float]) -> List[str]:
    """Build bar color gradient highlighting the highest correlation lag."""
    valid_vals = [v for v in corrs.values() if pd.notna(v)]
    if not valid_vals:
        return ["#4B9CD3" for _ in corrs]

    best_val = max(valid_vals)
    min_val = min(valid_vals)
    span = best_val - min_val

    colors = []
    for v in corrs.values():
        if pd.isna(v):
            colors.append("rgba(150,150,150,0.35)")
        elif np.isclose(v, best_val):
            colors.append("#00E676")  # Bright highlight for highest correlation
        else:
            ratio = (v - min_val) / span if span > 0 else 0.5
            r = int(45 + 30 * (1 - ratio))
            g = int(95 + 115 * ratio)
            b = int(145 + 75 * ratio)
            colors.append(f"rgb({r},{g},{b})")
    return colors


# ── Main data loading ────────────────────────────────────────────────────────
st.title(f"📰 Sentiment Overlay — {selected_ticker}")

with st.spinner("Loading price and news sentiment data..."):
    try:
        price_series = load_price_series(selected_ticker, start_str, end_str)
    except Exception:
        price_series = pd.Series(dtype=float, name=selected_ticker)
        logger.error(traceback.format_exc())

    if not NEWS_API_KEY:
        headlines_df = pd.DataFrame()
        st.warning(
            "NEWS_API_KEY is not configured in `.env`. "
            "Headline sentiment features require a NewsAPI key."
        )
    else:
        try:
            headlines_df = load_headlines(news_query, start_str, end_str)
        except Exception:
            headlines_df = pd.DataFrame()
            logger.error(traceback.format_exc())

    if not headlines_df.empty:
        scored_df = score_headlines(headlines_df)
        sent_series = daily_sentiment(scored_df, date_col="publishedAt")
        nlp_event_dates = detect_ai_events_nlp(
            scored_df,
            sentiment_threshold=SENTIMENT_THRESHOLD,
            keywords=AI_KEYWORDS,
        )
    else:
        scored_df = pd.DataFrame()
        sent_series = pd.Series(dtype=float, name="daily_sentiment")
        nlp_event_dates = []

# Compute lag correlations across [-5, ..., 5]
lags = list(range(lag_min, lag_max + 1))
lag_corrs: Dict[int, float] = {}
if not sent_series.empty and not price_series.empty:
    for lag in lags:
        lag_corrs[lag] = sentiment_price_corr(sent_series, price_series, lag=lag)
else:
    lag_corrs = {lag: np.nan for lag in lags}

selected_corr = lag_corrs.get(selected_lag, np.nan)
valid_lag_corrs = {k: v for k, v in lag_corrs.items() if pd.notna(v)}
best_lag = (
    max(valid_lag_corrs, key=valid_lag_corrs.get) if valid_lag_corrs else None
)
avg_sentiment = float(sent_series.mean()) if not sent_series.empty else np.nan

# ── Row 1: Metric Cards ──────────────────────────────────────────────────────
col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric(
        f"Pearson Corr (lag {selected_lag:+d}d)",
        fmt_ratio(selected_corr, decimals=3) if pd.notna(selected_corr) else "—",
    )
with col2:
    if best_lag is not None:
        st.metric(
            "Best Lag (days)",
            f"{best_lag:+d}",
            delta=f"r = {valid_lag_corrs[best_lag]:.3f}",
            delta_color="off",
        )
    else:
        st.metric("Best Lag (days)", "—")
with col3:
    st.metric(
        "Avg Daily Sentiment",
        fmt_ratio(avg_sentiment, decimals=3) if pd.notna(avg_sentiment) else "—",
    )
with col4:
    st.metric("NLP Events Detected", len(nlp_event_dates))

if headlines_df.empty and NEWS_API_KEY:
    st.info(
        "No news articles were returned for this query/date range. "
        "Note that the NewsAPI free tier covers only the past ~30 days."
    )
elif NEWS_API_KEY and pd.Timestamp(start_date) < (
    pd.Timestamp.today().normalize() - pd.Timedelta(days=30)
):
    st.caption(
        f"Note: Price history uses your full selected range ({start_str} to {end_str}), "
        "while NewsAPI free-tier headlines are automatically limited to the most recent ~30 days."
    )

# ── Row 2: Dual-Axis Price vs Daily Sentiment Chart (full width) ─────────────
st.markdown("---")
st.subheader(f"{selected_ticker} Price vs Daily News Sentiment")

if price_series.empty and sent_series.empty:
    st.info("No price or sentiment data available to plot.")
else:
    fig_overlay = make_subplots(specs=[[{"secondary_y": True}]])

    # Left Y axis: stock price line
    if not price_series.empty:
        fig_overlay.add_trace(
            go.Scatter(
                x=price_series.index,
                y=price_series.values,
                mode="lines",
                name=f"{selected_ticker} Close",
                line=dict(color="#4B9CD3", width=2),
                hovertemplate=(
                    f"{selected_ticker}<br>Date: %{{x|%Y-%m-%d}}"
                    "<br>Close: $%{y:.2f}<extra></extra>"
                ),
            ),
            secondary_y=False,
        )

    # Right Y axis: daily sentiment bars (green positive, red negative)
    if not sent_series.empty:
        bar_colors = [
            "rgba(46, 204, 113, 0.7)" if v >= 0 else "rgba(231, 76, 60, 0.7)"
            for v in sent_series.values
        ]
        fig_overlay.add_trace(
            go.Bar(
                x=sent_series.index,
                y=sent_series.values,
                name="Daily Sentiment",
                marker_color=bar_colors,
                hovertemplate=(
                    "Date: %{x|%Y-%m-%d}"
                    "<br>Sentiment: %{y:+.3f}<extra></extra>"
                ),
            ),
            secondary_y=True,
        )

    # Optional vertical lines for NLP-detected event dates
    if show_nlp_events and nlp_event_dates:
        for ev_date in nlp_event_dates:
            ev_ts = pd.to_datetime(ev_date)
            fig_overlay.add_vline(
                x=ev_ts,
                line_dash="dot",
                line_color="rgba(241, 196, 15, 0.75)",
                line_width=1.2,
            )

    fig_overlay.update_layout(
        title=dict(
            text=f"{selected_ticker} Price & VADER Daily Sentiment",
            font=dict(size=15),
        ),
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Arial", size=12, color="#E0E0E0"),
        margin=dict(l=40, r=40, t=60, b=40),
        hovermode="x unified",
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
        height=480,
    )
    fig_overlay.update_xaxes(
        title_text="Date",
        showgrid=True,
        gridcolor="rgba(255,255,255,0.07)",
    )
    fig_overlay.update_yaxes(
        title_text=f"{selected_ticker} Price (USD)",
        secondary_y=False,
        showgrid=True,
        gridcolor="rgba(255,255,255,0.07)",
    )
    fig_overlay.update_yaxes(
        title_text="Daily Sentiment (VADER Compound)",
        secondary_y=True,
        range=[-1, 1],
        showgrid=False,
    )

    st.plotly_chart(fig_overlay, width="stretch")

# ── Row 3: Lag Correlation Bar Chart (full width) ────────────────────────────
st.markdown("---")
st.subheader("Sentiment–Return Correlation by Lag")

if not valid_lag_corrs:
    st.info(
        "Insufficient overlapping days (minimum 10 required) between news sentiment "
        "and stock returns to compute lag correlations."
    )
else:
    y_vals = [0.0 if pd.isna(lag_corrs[l]) else lag_corrs[l] for l in lags]
    text_labels = [
        f"{lag_corrs[l]:+.3f}" if pd.notna(lag_corrs[l]) else "N/A"
        for l in lags
    ]
    colors = _lag_bar_colors(lag_corrs)

    fig_lag = go.Figure(
        data=[
            go.Bar(
                x=[f"{l:+d}d" for l in lags],
                y=y_vals,
                marker_color=colors,
                text=text_labels,
                textposition="outside",
                hovertemplate="Lag: %{x}<br>Pearson r: %{text}<extra></extra>",
            )
        ]
    )
    fig_lag.add_hline(y=0, line_color="rgba(255,255,255,0.4)", line_width=1)
    fig_lag.update_layout(
        title=dict(
            text=(
                f"Pearson Correlation: Daily Sentiment vs {selected_ticker} Log Returns "
                "(positive lag = sentiment leads price)"
            ),
            font=dict(size=14),
        ),
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Arial", size=12, color="#E0E0E0"),
        margin=dict(l=40, r=40, t=60, b=40),
        xaxis=dict(
            title="Lag (days)",
            showgrid=True,
            gridcolor="rgba(255,255,255,0.07)",
        ),
        yaxis=dict(
            title="Pearson Correlation (r)",
            showgrid=True,
            gridcolor="rgba(255,255,255,0.07)",
        ),
        height=380,
    )
    st.plotly_chart(fig_lag, width="stretch")

# ── Row 4: Headline Browser Expander ─────────────────────────────────────────
with st.expander("Headline browser"):
    if scored_df.empty:
        st.info("No scored headlines available to display.")
    else:
        browser_df = scored_df.copy()
        browser_df["_abs_compound"] = browser_df["vader_compound"].abs()
        browser_df = (
            browser_df.sort_values("_abs_compound", ascending=False)
            .head(20)
            .drop(columns=["_abs_compound"])
        )

        display_cols = [
            c
            for c in ["publishedAt", "source", "title", "vader_compound", "url"]
            if c in browser_df.columns
        ]
        display_df = browser_df[display_cols].copy()

        styled_headlines = display_df.style.map(
            _color_sentiment, subset=["vader_compound"]
        )

        st.dataframe(
            styled_headlines,
            width="stretch",
            hide_index=True,
            column_config={
                "publishedAt": st.column_config.TextColumn("Date"),
                "source": st.column_config.TextColumn("Source"),
                "title": st.column_config.TextColumn("Headline", width="large"),
                "vader_compound": st.column_config.NumberColumn(
                    "VADER Compound",
                    format="%+.3f",
                    help="Score from -1.0 (most negative) to +1.0 (most positive).",
                ),
                "url": st.column_config.LinkColumn("Link"),
            },
        )
