# pages/4_sector_heatmap.py
"""
Sector Heatmap page: Return correlation matrix, sector return heatmap,
top/bottom performers, rolling beta vs benchmark, and beta changes around AI events.
"""

import logging
import traceback
from typing import Dict, List

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.heatmap import correlation_heatmap, sector_return_heatmap
from config import (
    AI_ADJACENT_TICKERS,
    AI_EVENTS,
    AI_INDEX_TICKER,
    AI_TICKERS,
    ALL_TICKERS,
    BENCHMARK_TICKER,
    CACHE_TTL_SECONDS,
    DEFAULT_START_DATE,
    ROLLING_BETA_WINDOW,
)
from data.stock_loader import fetch_ohlcv, get_ai_basket, get_benchmark
from features.beta import beta_change_event, rolling_beta
from features.returns import log_returns

logger = logging.getLogger(__name__)

# ── Page config (must be first Streamlit call) ──────────────────────────────
st.set_page_config(page_title="Sector Heatmap", layout="wide")

# ── Read global session state ────────────────────────────────────────────────
start_date = st.session_state.get(
    "start_date", pd.Timestamp(DEFAULT_START_DATE).date()
)
end_date = st.session_state.get("end_date", pd.Timestamp.today().date())
default_basket = st.session_state.get("basket", "AI Pure-Play")

start_str = pd.Timestamp(start_date).strftime("%Y-%m-%d")
end_str = pd.Timestamp(end_date).strftime("%Y-%m-%d")

# ── Page-local sidebar controls ──────────────────────────────────────────────
universe_options = ["AI Pure-Play", "AI Adjacent", "Both"]
default_universe_idx = (
    universe_options.index(default_basket)
    if default_basket in universe_options
    else 0
)

universe = st.sidebar.radio(
    "Universe",
    options=universe_options,
    index=default_universe_idx,
)

corr_window = st.sidebar.selectbox(
    "Correlation window",
    options=["3M", "6M", "1Y", "Full period"],
    index=2,
)

beta_window = st.sidebar.slider(
    "Beta window (days)",
    min_value=20,
    max_value=120,
    value=ROLLING_BETA_WINDOW,
)

benchmark_label = st.sidebar.selectbox(
    "Benchmark",
    options=["S&P 500 (SPY)", "Nasdaq (QQQ)"],
    index=0,
)

benchmark_symbol = (
    BENCHMARK_TICKER if "SPY" in benchmark_label else AI_INDEX_TICKER
)
benchmark_col = f"{benchmark_symbol}_Close"


# ── Helpers ──────────────────────────────────────────────────────────────────
def _dedupe(tickers: List[str]) -> List[str]:
    """Preserve order while removing duplicate tickers (e.g. QCOM overlap)."""
    return list(dict.fromkeys(tickers))


def _build_sector_map() -> Dict[str, str]:
    """Map every ticker in ALL_TICKERS to its AI universe group."""
    sector_map: Dict[str, str] = {}
    for ticker in AI_ADJACENT_TICKERS:
        sector_map[ticker] = "AI Adjacent"
    for ticker in AI_TICKERS:
        sector_map[ticker] = "AI Pure-Play"
    return sector_map


def _slice_by_window(returns_df: pd.DataFrame, window_label: str) -> pd.DataFrame:
    """Slice a DatetimeIndex returns DataFrame to the trailing window."""
    if returns_df.empty or window_label == "Full period":
        return returns_df

    end_ts = returns_df.index.max()
    offsets = {
        "3M": pd.DateOffset(months=3),
        "6M": pd.DateOffset(months=6),
        "1Y": pd.DateOffset(years=1),
    }
    offset = offsets.get(window_label)
    if offset is None:
        return returns_df

    start_ts = end_ts - offset
    return returns_df.loc[returns_df.index >= start_ts]


def _color_signed(val) -> str:
    """Return CSS text color for positive/negative numeric values."""
    if pd.isna(val):
        return ""
    if val > 0:
        return "color: #2ECC71;"
    if val < 0:
        return "color: #E74C3C;"
    return ""


@st.cache_data(ttl=CACHE_TTL_SECONDS)
def load_close_prices(
    tickers: tuple, start: str, end: str
) -> pd.DataFrame:
    """Fetch OHLCV data for tickers and return a combined Close price DataFrame."""
    ohlcv = fetch_ohlcv(list(tickers), start, end)
    close_map = {}
    for ticker in tickers:
        df = ohlcv.get(ticker, pd.DataFrame())
        if not df.empty and "Close" in df.columns:
            close_map[ticker] = df["Close"]
    if not close_map:
        return pd.DataFrame()
    prices_df = pd.DataFrame(close_map).sort_index()
    prices_df = prices_df.ffill(limit=2)
    return prices_df


@st.cache_data(ttl=CACHE_TTL_SECONDS)
def load_benchmark_data(start: str, end: str) -> pd.DataFrame:
    """Fetch SPY and QQQ benchmark price data."""
    return get_benchmark(start, end)


# ── Main data loading ────────────────────────────────────────────────────────
st.title("🗺️ Sector Heatmap & Rolling Beta")

all_unique_tickers = _dedupe(ALL_TICKERS)
selected_tickers_raw = _dedupe(get_ai_basket(universe))
sector_map = _build_sector_map()

with st.spinner("Loading sector price and benchmark data..."):
    try:
        all_prices_df = load_close_prices(
            tuple(all_unique_tickers), start_str, end_str
        )
    except Exception:
        st.error("Failed to fetch stock price data.")
        logger.error(traceback.format_exc())
        st.stop()

    if all_prices_df.empty:
        st.error("No price data available for the selected date range.")
        st.stop()

    try:
        benchmark_df = load_benchmark_data(start_str, end_str)
    except Exception:
        benchmark_df = pd.DataFrame()
        logger.error(traceback.format_exc())

all_returns_df = log_returns(all_prices_df)
all_returns_df.columns.name = "ticker"

available_selected = [t for t in selected_tickers_raw if t in all_returns_df.columns]
if not available_selected:
    st.error(f"No valid return series available for universe '{universe}'.")
    st.stop()

selected_returns_df = all_returns_df[available_selected]
corr_returns_df = _slice_by_window(selected_returns_df, corr_window)

# ── Row 1: Correlation Heatmap (full width) ──────────────────────────────────
st.subheader(f"Correlation Matrix — {universe} ({corr_window})")
if len(corr_returns_df) < 2 or corr_returns_df.shape[1] < 2:
    st.info("Insufficient return data to compute correlation matrix.")
else:
    try:
        fig_corr = correlation_heatmap(
            corr_returns_df,
            title=f"Return Correlation ({universe}, {corr_window})",
        )
        st.plotly_chart(fig_corr, width="stretch")
    except Exception:
        st.error("Failed to render correlation heatmap.")
        logger.error(traceback.format_exc())

# ── Row 2: Sector Return Heatmap (left) + Top/Bottom 5 Table (right) ─────────
st.markdown("---")
col_left, col_right = st.columns([1.35, 1])

with col_left:
    st.subheader("All Tickers vs Period Returns")
    try:
        fig_sector = sector_return_heatmap(all_returns_df, sector_map)
        st.plotly_chart(fig_sector, width="stretch")
    except Exception:
        st.error("Failed to render sector return heatmap.")
        logger.error(traceback.format_exc())

with col_right:
    st.subheader(f"Top 5 & Bottom 5 Performers ({corr_window})")
    if corr_returns_df.empty:
        st.info("No return data available for the selected window.")
    else:
        # Cumulative simple return from log returns over selected window
        period_simple_ret = (np.exp(corr_returns_df.sum()) - 1) * 100.0
        perf_df = (
            period_simple_ret.dropna()
            .sort_values(ascending=False)
            .reset_index()
        )
        perf_df.columns = ["Ticker", "Return (%)"]
        perf_df["Group"] = perf_df["Ticker"].map(
            lambda t: sector_map.get(t, "Unknown")
        )

        if len(perf_df) <= 10:
            top_count = (len(perf_df) + 1) // 2
            top_df = perf_df.head(top_count).copy()
            top_df["Rank Group"] = "Top Performers"
            bottom_df = perf_df.iloc[top_count:].copy()
            bottom_df["Rank Group"] = "Bottom Performers"
            display_perf = pd.concat([top_df, bottom_df], ignore_index=True)
        else:
            top_df = perf_df.head(5).copy()
            top_df["Rank Group"] = "Top 5"
            bottom_df = perf_df.tail(5).copy()
            bottom_df["Rank Group"] = "Bottom 5"
            display_perf = pd.concat([top_df, bottom_df], ignore_index=True)

        display_perf = display_perf[["Rank Group", "Ticker", "Group", "Return (%)"]]

        styled_perf = display_perf.style.map(_color_signed, subset=["Return (%)"])
        st.dataframe(
            styled_perf,
            width="stretch",
            hide_index=True,
            column_config={
                "Rank Group": st.column_config.TextColumn("Category"),
                "Ticker": st.column_config.TextColumn("Ticker"),
                "Group": st.column_config.TextColumn("Group"),
                "Return (%)": st.column_config.NumberColumn(
                    f"Return ({corr_window})",
                    format="%+.2f%%",
                ),
            },
        )

# ── Row 3: Rolling Beta Chart (full width) ───────────────────────────────────
st.markdown("---")
st.subheader(
    f"Rolling {beta_window}-Day Beta vs {benchmark_label} ({universe})"
)

beta_series_map: Dict[str, pd.Series] = {}

if benchmark_df.empty or benchmark_col not in benchmark_df.columns:
    st.warning(f"Benchmark data for {benchmark_label} is unavailable.")
else:
    bench_prices = benchmark_df[[benchmark_col]].dropna()
    bench_returns = log_returns(bench_prices)[benchmark_col]

    fig_beta = go.Figure()
    for ticker in available_selected:
        aligned = pd.concat(
            [all_returns_df[ticker], bench_returns], axis=1, join="inner"
        ).dropna()
        if len(aligned) < beta_window:
            continue

        beta_s = rolling_beta(
            aligned.iloc[:, 0], aligned.iloc[:, 1], window=beta_window
        )
        beta_s.name = ticker
        beta_series_map[ticker] = beta_s

        fig_beta.add_trace(
            go.Scatter(
                x=beta_s.index,
                y=beta_s.values,
                mode="lines",
                name=ticker,
                hovertemplate=(
                    f"{ticker}<br>Date: %{{x|%Y-%m-%d}}"
                    "<br>Beta: %{y:.2f}<extra></extra>"
                ),
            )
        )

    if not beta_series_map:
        st.info(
            f"Not enough overlapping data to compute {beta_window}-day rolling beta."
        )
    else:
        fig_beta.add_hline(
            y=1.0,
            line_dash="dash",
            line_color="rgba(255,255,255,0.6)",
            line_width=1.5,
            annotation_text="Beta = 1.0",
            annotation_position="top left",
        )
        fig_beta.update_layout(
            title=dict(
                text=f"Rolling {beta_window}-Day Beta vs {benchmark_symbol}",
                font=dict(size=15),
            ),
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Arial", size=12, color="#E0E0E0"),
            margin=dict(l=40, r=140, t=60, b=40),
            xaxis=dict(
                title="Date",
                showgrid=True,
                gridcolor="rgba(255,255,255,0.07)",
            ),
            yaxis=dict(
                title=f"Beta ({benchmark_symbol})",
                showgrid=True,
                gridcolor="rgba(255,255,255,0.07)",
            ),
            legend=dict(
                title="Ticker",
                orientation="v",
                yanchor="top",
                y=1.0,
                xanchor="left",
                x=1.02,
            ),
            height=500,
        )
        st.plotly_chart(fig_beta, width="stretch")

# ── Row 4: Beta Change Around Recent AI Events ───────────────────────────────
with st.expander("Beta change around events"):
    if not beta_series_map:
        st.info("Rolling beta series are required to compute event beta changes.")
    else:
        recent_events = AI_EVENTS[-5:]
        event_rows = []
        for event in recent_events:
            label = event["label"]
            ev_date = event["date"]

            pre_vals = []
            post_vals = []
            delta_vals = []

            for beta_s in beta_series_map.values():
                res = beta_change_event(beta_s, ev_date)
                if pd.notna(res.get("pre_beta")):
                    pre_vals.append(res["pre_beta"])
                if pd.notna(res.get("post_beta")):
                    post_vals.append(res["post_beta"])
                if pd.notna(res.get("delta")):
                    delta_vals.append(res["delta"])

            pre_mean = float(np.mean(pre_vals)) if pre_vals else np.nan
            post_mean = float(np.mean(post_vals)) if post_vals else np.nan
            delta_mean = float(np.mean(delta_vals)) if delta_vals else np.nan

            event_rows.append(
                {
                    "event": label,
                    "pre_beta": pre_mean,
                    "post_beta": post_mean,
                    "delta": delta_mean,
                }
            )

        event_df = pd.DataFrame(event_rows)
        styled_events = event_df.style.map(_color_signed, subset=["delta"])

        st.caption(
            f"Mean pre/post rolling {beta_window}-day beta (±30 trading days) "
            f"across {len(beta_series_map)} tickers in {universe} vs {benchmark_symbol}."
        )
        st.dataframe(
            styled_events,
            width="stretch",
            hide_index=True,
            column_config={
                "event": st.column_config.TextColumn("event"),
                "pre_beta": st.column_config.NumberColumn(
                    "pre_beta", format="%.3f"
                ),
                "post_beta": st.column_config.NumberColumn(
                    "post_beta", format="%.3f"
                ),
                "delta": st.column_config.NumberColumn(
                    "delta", format="%+.3f"
                ),
            },
        )
