# pages/6_simulator.py
"""
Portfolio Simulator page: Custom AI stock basket weights, rebalancing
simulation, benchmark comparison, drawdown analysis, and monthly returns heatmap.
"""

import logging
import traceback
from typing import Dict, List

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from config import (
    AI_TICKERS,
    CACHE_TTL_SECONDS,
    DEFAULT_INITIAL_CAPITAL,
    DEFAULT_START_DATE,
)
from data.stock_loader import fetch_ohlcv, get_benchmark
from features.returns import log_returns
from utils.formatting import fmt_dollar, fmt_pct, fmt_ratio

logger = logging.getLogger(__name__)

# ── Page config (must be first Streamlit call) ──────────────────────────────
st.set_page_config(page_title="Portfolio Simulator", layout="wide")

# ── Read global session state ────────────────────────────────────────────────
start_date = st.session_state.get(
    "start_date", pd.Timestamp(DEFAULT_START_DATE).date()
)
end_date = st.session_state.get("end_date", pd.Timestamp.today().date())
basket = st.session_state.get("basket", "AI Pure-Play")  # global state read

start_str = pd.Timestamp(start_date).strftime("%Y-%m-%d")
end_str = pd.Timestamp(end_date).strftime("%Y-%m-%d")

# ── Page-local sidebar controls ──────────────────────────────────────────────
selected_tickers: List[str] = st.sidebar.multiselect(
    "Tickers",
    options=AI_TICKERS,
    default=AI_TICKERS[:5],
)

if len(selected_tickers) > 10:
    st.sidebar.warning(
        f"You selected {len(selected_tickers)} tickers. "
        "Consider selecting 10 or fewer for clearer weighting and faster loading."
    )

if not selected_tickers:
    st.title("💼 Portfolio Simulator")
    st.info("Select at least one ticker in the sidebar to run the simulation.")
    st.stop()

# Ensure session_state holds a persistent weight for each selected ticker
n_tickers = len(selected_tickers)
default_w = 1.0 / n_tickers

prev_tickers = st.session_state.get("p6_prev_tickers", [])
if set(prev_tickers) != set(selected_tickers):
    # Initialize newly added tickers to equal weight
    for t in selected_tickers:
        key = f"p6_weight_{t}"
        if key not in st.session_state:
            st.session_state[key] = default_w
    st.session_state["p6_prev_tickers"] = list(selected_tickers)


def _normalise_weights_callback(tickers: List[str]) -> None:
    """Normalise session_state weights for active tickers to sum to 1.0."""
    vals = {t: float(st.session_state.get(f"p6_weight_{t}", 0.0)) for t in tickers}
    total_w = sum(vals.values())
    if total_w > 0:
        for t in tickers:
            st.session_state[f"p6_weight_{t}"] = vals[t] / total_w
    else:
        equal_w = 1.0 / len(tickers)
        for t in tickers:
            st.session_state[f"p6_weight_{t}"] = equal_w


st.sidebar.markdown("### Weights")
weights: Dict[str, float] = {}
for ticker in selected_tickers:
    key = f"p6_weight_{ticker}"
    if key not in st.session_state:
        st.session_state[key] = default_w
    weights[ticker] = st.sidebar.slider(
        ticker,
        min_value=0.0,
        max_value=1.0,
        step=0.01,
        key=key,
    )

total_weight = sum(weights.values())
if not np.isclose(total_weight, 1.0, atol=1e-3):
    st.sidebar.warning(
        f"Weights sum to {total_weight:.2f} (should be 1.00)."
    )
    st.sidebar.button(
        "Normalise weights",
        on_click=_normalise_weights_callback,
        args=(selected_tickers,),
    )

start_capital = float(
    st.sidebar.number_input(
        "Starting capital ($)",
        min_value=1_000,
        value=int(DEFAULT_INITIAL_CAPITAL),
        step=10_000,
    )
)

rebalance_freq = st.sidebar.selectbox(
    "Rebalance frequency",
    options=["Daily", "Weekly", "Monthly", "None (buy-and-hold)"],
    index=2,
)

compare_spy = st.sidebar.checkbox(
    "Compare to SPY",
    value=True,
)


# ── Cached data loaders ──────────────────────────────────────────────────────
@st.cache_data(ttl=CACHE_TTL_SECONDS)
def load_prices(
    tickers: tuple, start: str, end: str
) -> Dict[str, pd.DataFrame]:
    """Fetch OHLCV data for selected tickers."""
    return fetch_ohlcv(list(tickers), start, end)


@st.cache_data(ttl=CACHE_TTL_SECONDS)
def load_benchmark(start: str, end: str) -> pd.DataFrame:
    """Fetch SPY/QQQ benchmark prices."""
    return get_benchmark(start, end)


# ── Portfolio simulation helpers ─────────────────────────────────────────────
def simulate_portfolio_nav(
    ret_matrix: pd.DataFrame,
    weights_series: pd.Series,
    initial_capital: float,
    freq: str,
) -> pd.Series:
    """
    Simulate portfolio NAV from aligned log returns matrix and target weights.

    Supports 'Daily', 'Weekly', 'Monthly', and 'None (buy-and-hold)'.
    """
    # Convert log returns to simple returns for accurate dollar drift
    simple_ret = np.expm1(ret_matrix)
    w = weights_series.reindex(simple_ret.columns).fillna(0.0).values
    dates = simple_ret.index

    if freq == "Daily":
        port_daily = simple_ret.values @ w
        nav_vals = initial_capital * np.cumprod(1.0 + port_daily)
        return pd.Series(nav_vals, index=dates, name="Portfolio_NAV")

    # Holdings-based simulation for Weekly, Monthly, and Buy-and-Hold
    holdings = initial_capital * w.copy()
    nav_list = []
    prev_period = None

    for i, (dt, row) in enumerate(zip(dates, simple_ret.values)):
        if freq == "Weekly":
            iso = dt.isocalendar()
            cur_period = (iso.year, iso.week)
        elif freq == "Monthly":
            cur_period = (dt.year, dt.month)
        else:
            cur_period = None

        # Rebalance at start of new week/month before applying that day's return
        if i > 0 and cur_period is not None and cur_period != prev_period:
            total_val = holdings.sum()
            holdings = total_val * w

        holdings = holdings * (1.0 + row)
        nav_list.append(holdings.sum())
        prev_period = cur_period

    return pd.Series(nav_list, index=dates, name="Portfolio_NAV")


def compute_metrics(nav: pd.Series, initial_capital: float) -> Dict[str, float]:
    """Compute the 7 portfolio performance and risk metrics."""
    if nav.empty or initial_capital <= 0:
        return {
            "total_return": np.nan,
            "annualised_return": np.nan,
            "sharpe": np.nan,
            "sortino": np.nan,
            "max_drawdown": np.nan,
            "calmar": np.nan,
            "volatility": np.nan,
        }

    # Daily returns including day 1 vs initial_capital
    first_ret = (nav.iloc[0] / initial_capital) - 1.0
    daily_ret = nav.pct_change()
    daily_ret.iloc[0] = first_ret
    daily_ret = daily_ret.dropna()

    n_days = len(nav)
    total_return = (nav.iloc[-1] / initial_capital) - 1.0
    annualised_return = (1.0 + total_return) ** (252.0 / n_days) - 1.0

    ret_mean = float(daily_ret.mean())
    ret_std = float(daily_ret.std(ddof=1)) if len(daily_ret) > 1 else np.nan
    volatility = ret_std * np.sqrt(252.0) if pd.notna(ret_std) else np.nan

    sharpe = (
        (ret_mean / ret_std) * np.sqrt(252.0)
        if pd.notna(ret_std) and ret_std > 0
        else np.nan
    )

    downside = daily_ret[daily_ret < 0]
    downside_std = float(downside.std(ddof=1)) if len(downside) > 1 else np.nan
    sortino = (
        (ret_mean / downside_std) * np.sqrt(252.0)
        if pd.notna(downside_std) and downside_std > 0
        else np.nan
    )

    drawdown = (nav / nav.cummax()) - 1.0
    max_drawdown = float(drawdown.min())
    calmar = (
        abs(annualised_return / max_drawdown)
        if max_drawdown != 0 and pd.notna(max_drawdown)
        else np.nan
    )

    return {
        "total_return": float(total_return),
        "annualised_return": float(annualised_return),
        "sharpe": float(sharpe) if pd.notna(sharpe) else np.nan,
        "sortino": float(sortino) if pd.notna(sortino) else np.nan,
        "max_drawdown": float(max_drawdown),
        "calmar": float(calmar) if pd.notna(calmar) else np.nan,
        "volatility": float(volatility) if pd.notna(volatility) else np.nan,
    }


def build_monthly_returns_matrix(nav: pd.Series) -> pd.DataFrame:
    """Pivot monthly compounded returns into a Year × Month matrix."""
    monthly_nav = nav.resample("ME").last()
    monthly_ret = monthly_nav.pct_change().dropna()
    if monthly_ret.empty:
        return pd.DataFrame()

    df = monthly_ret.to_frame(name="ret")
    df["Year"] = df.index.year
    df["Month"] = df.index.month

    month_names = [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ]
    pivot = df.pivot(index="Year", columns="Month", values="ret")
    pivot = pivot.reindex(columns=range(1, 13))
    pivot.columns = month_names
    return pivot


# ── Main data loading & computation ──────────────────────────────────────────
st.title("💼 Portfolio Simulator")

if total_weight <= 0:
    st.warning("Total portfolio weight is 0. Increase a slider or click Normalise weights.")
    st.stop()

with st.spinner("Running portfolio simulation..."):
    try:
        prices = load_prices(tuple(selected_tickers), start_str, end_str)
    except Exception:
        st.error("Failed to fetch stock price data.")
        logger.error(traceback.format_exc())
        st.stop()

    ret_cols = {}
    for ticker in selected_tickers:
        df_t = prices.get(ticker, pd.DataFrame())
        if not df_t.empty and "Close" in df_t.columns:
            lr = log_returns(df_t[["Close"]])
            if "Close" in lr.columns:
                ret_cols[ticker] = lr["Close"]

    if not ret_cols:
        st.error("No valid price data available for the selected tickers and date range.")
        st.stop()

    ret_matrix = pd.DataFrame(ret_cols).dropna()
    if len(ret_matrix) < 2:
        st.error("Insufficient overlapping trading days to simulate portfolio performance.")
        st.stop()

    weights_series = pd.Series(
        {t: weights[t] for t in ret_matrix.columns}
    )

    nav = simulate_portfolio_nav(
        ret_matrix=ret_matrix,
        weights_series=weights_series,
        initial_capital=start_capital,
        freq=rebalance_freq,
    )
    metrics = compute_metrics(nav, start_capital)
    drawdown_series = (nav / nav.cummax()) - 1.0

    spy_nav = pd.Series(dtype=float, name="SPY_NAV")
    if compare_spy:
        try:
            bench_df = load_benchmark(start_str, end_str)
            if not bench_df.empty and "SPY_Close" in bench_df.columns:
                spy_close = bench_df["SPY_Close"].reindex(nav.index).ffill().dropna()
                if not spy_close.empty:
                    spy_nav = start_capital * (spy_close / spy_close.iloc[0])
                    spy_nav.name = "SPY_NAV"
        except Exception:
            logger.error(traceback.format_exc())

# ── Row 1: Metric Cards ──────────────────────────────────────────────────────
col1, col2, col3, col4 = st.columns(4)
with col1:
    st.metric(
        "Total Return",
        fmt_pct(metrics["total_return"]),
        delta=fmt_dollar(nav.iloc[-1] - start_capital),
    )
with col2:
    st.metric(
        "Sharpe Ratio",
        fmt_ratio(metrics["sharpe"]),
    )
with col3:
    st.metric(
        "Max Drawdown",
        fmt_pct(metrics["max_drawdown"]),
    )
with col4:
    st.metric(
        "Annualised Volatility",
        fmt_pct(metrics["volatility"], sign=False),
    )

# ── Row 2: NAV Line Chart (full width) ───────────────────────────────────────
st.markdown("---")
st.subheader(
    f"Portfolio NAV ({rebalance_freq}) — {fmt_dollar(start_capital, decimals=0)} Initial"
)

fig_nav = go.Figure()
fig_nav.add_trace(
    go.Scatter(
        x=nav.index,
        y=nav.values,
        mode="lines",
        name="AI Portfolio",
        line=dict(color="#2ECC71", width=2.2),
        hovertemplate="Date: %{x|%Y-%m-%d}<br>Portfolio NAV: $%{y:,.2f}<extra></extra>",
    )
)

if compare_spy and not spy_nav.empty:
    fig_nav.add_trace(
        go.Scatter(
            x=spy_nav.index,
            y=spy_nav.values,
            mode="lines",
            name="S&P 500 (SPY)",
            line=dict(color="#4B9CD3", width=1.8, dash="dash"),
            hovertemplate="Date: %{x|%Y-%m-%d}<br>SPY NAV: $%{y:,.2f}<extra></extra>",
        )
    )

fig_nav.update_layout(
    title=dict(text="Growth of Initial Capital", font=dict(size=15)),
    template="plotly_dark",
    paper_bgcolor="rgba(0,0,0,0)",
    plot_bgcolor="rgba(0,0,0,0)",
    font=dict(family="Arial", size=12, color="#E0E0E0"),
    margin=dict(l=40, r=40, t=60, b=40),
    hovermode="x unified",
    xaxis=dict(
        title="Date",
        showgrid=True,
        gridcolor="rgba(255,255,255,0.07)",
    ),
    yaxis=dict(
        title="Portfolio Value (USD)",
        tickprefix="$",
        tickformat=",.0f",
        showgrid=True,
        gridcolor="rgba(255,255,255,0.07)",
    ),
    legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    height=440,
)
st.plotly_chart(fig_nav, width="stretch")

# ── Row 3: Drawdown Chart (left) + Monthly Returns Heatmap (right) ───────────
st.markdown("---")
col_left, col_right = st.columns(2)

with col_left:
    st.subheader("Portfolio Drawdown")
    fig_dd = go.Figure()
    fig_dd.add_trace(
        go.Scatter(
            x=drawdown_series.index,
            y=drawdown_series.values,
            mode="lines",
            name="Drawdown",
            line=dict(color="#E74C3C", width=1.5),
            fill="tozeroy",
            fillcolor="rgba(231, 76, 60, 0.3)",
            hovertemplate="Date: %{x|%Y-%m-%d}<br>Drawdown: %{y:.2%}<extra></extra>",
        )
    )
    fig_dd.update_layout(
        title=dict(text="Underwater Curve (Peak-to-Trough)", font=dict(size=14)),
        template="plotly_dark",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Arial", size=12, color="#E0E0E0"),
        margin=dict(l=40, r=40, t=60, b=40),
        xaxis=dict(
            title="Date",
            showgrid=True,
            gridcolor="rgba(255,255,255,0.07)",
        ),
        yaxis=dict(
            title="Drawdown",
            tickformat=".0%",
            showgrid=True,
            gridcolor="rgba(255,255,255,0.07)",
        ),
        height=380,
    )
    st.plotly_chart(fig_dd, width="stretch")

with col_right:
    st.subheader("Monthly Returns Heatmap")
    monthly_pivot = build_monthly_returns_matrix(nav)
    if monthly_pivot.empty:
        st.info("Not enough data to compute monthly returns.")
    else:
        z_vals = monthly_pivot.values
        max_abs = float(np.nanmax(np.abs(z_vals))) if np.any(np.isfinite(z_vals)) else 0.1
        bound = max(max_abs, 0.05)

        text_vals = np.where(
            np.isfinite(z_vals),
            np.char.add(np.round(z_vals * 100, 1).astype(str), "%"),
            "",
        )

        fig_monthly = go.Figure(
            data=go.Heatmap(
                z=z_vals,
                x=monthly_pivot.columns.tolist(),
                y=[str(yr) for yr in monthly_pivot.index.tolist()],
                colorscale="RdYlGn",
                zmin=-bound,
                zmax=bound,
                text=text_vals,
                texttemplate="%{text}",
                textfont_size=10,
                colorbar=dict(title="Return", tickformat=".0%"),
                hovertemplate="Year: %{y}<br>Month: %{x}<br>Return: %{z:.2%}<extra></extra>",
                hoverongaps=False,
            )
        )
        fig_monthly.update_layout(
            title=dict(text="Calendar Month Returns", font=dict(size=14)),
            template="plotly_dark",
            paper_bgcolor="rgba(0,0,0,0)",
            plot_bgcolor="rgba(0,0,0,0)",
            font=dict(family="Arial", size=12, color="#E0E0E0"),
            margin=dict(l=40, r=40, t=60, b=40),
            xaxis=dict(title="Month"),
            yaxis=dict(title="Year", autorange="reversed"),
            height=380,
        )
        st.plotly_chart(fig_monthly, width="stretch")

# ── Row 4: Full Metrics Table Expander ───────────────────────────────────────
with st.expander("Full metrics table"):
    metrics_rows = [
        {"Metric": "Total return", "Value": fmt_pct(metrics["total_return"])},
        {"Metric": "Annualised return", "Value": fmt_pct(metrics["annualised_return"])},
        {"Metric": "Sharpe ratio", "Value": fmt_ratio(metrics["sharpe"])},
        {"Metric": "Sortino ratio", "Value": fmt_ratio(metrics["sortino"])},
        {"Metric": "Max drawdown", "Value": fmt_pct(metrics["max_drawdown"])},
        {"Metric": "Calmar ratio", "Value": fmt_ratio(metrics["calmar"])},
        {"Metric": "Volatility", "Value": fmt_pct(metrics["volatility"], sign=False)},
    ]
    metrics_df = pd.DataFrame(metrics_rows)
    st.dataframe(metrics_df, width="stretch", hide_index=True)
