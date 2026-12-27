"""Backtest a weighted stock portfolio against SPY over common trading dates."""
from datetime import timedelta

import numpy as np
import pandas as pd
import streamlit as st

from components.heatmap import matrix_chart
from components.research import series_chart, value_rows
from config import BENCHMARK_TICKER, DEFAULT_INITIAL_CAPITAL, DEFAULT_REBALANCE_FREQUENCY
from data import fetch_ohlcv, get_ai_basket
from features.portfolio import build_monthly_returns_matrix, compute_metrics, simulate_portfolio_nav
from features.returns import log_returns
from utils.formatting import fmt_dollar, fmt_pct, fmt_ratio


def adjust_weights(symbols, equal):
    keys = [f"weight_{symbol}" for symbol in symbols]
    total = sum(st.session_state[key] for key in keys)
    for key in keys:
        st.session_state[key] = 100 / len(keys) if equal or not total else 100 * st.session_state[key] / total


def allocation_editor(symbols, saved):
    with st.expander("Edit weights"):
        left, right = st.columns(2)
        left.button("Equal weights", on_click=adjust_weights, args=(symbols, True), key="weights_equal")
        right.button("Normalise", on_click=adjust_weights, args=(symbols, False), key="weights_normalise")
        inputs = {}
        cols = st.columns(min(5, len(symbols)))
        for i, symbol in enumerate(symbols):
            key = f"weight_{symbol}"
            if key not in st.session_state:
                st.session_state[key] = saved.get(symbol, 100 / len(symbols))
            inputs[symbol] = cols[i % len(cols)].number_input(
                f"{symbol} (%)", min_value=0., max_value=100., step=1., format="%.2f", key=key)
        st.caption(f"Entered total · {sum(inputs.values()):.2f}% · The simulation scales positive weights to 100%.")
    return pd.Series(inputs)


def metric_table(portfolio, benchmark):
    labels = {"total_return": "Total return", "annualised_return": "Annualised return",
              "volatility": "Annualised volatility", "max_drawdown": "Maximum drawdown",
              "sharpe": "Sharpe ratio", "sortino": "Sortino ratio", "calmar": "Calmar ratio"}

    def formatted(metrics):
        return [fmt_ratio(metrics[k]) if k in ("sharpe", "sortino", "calmar")
                else fmt_pct(metrics[k], sign=k != "volatility") for k in labels]

    rows = {"Metric": list(labels.values()), "Portfolio": formatted(portfolio)}
    if benchmark:
        rows[BENCHMARK_TICKER] = formatted(benchmark)
    st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
    st.caption("Annualised over 252 sessions. Sharpe and Sortino assume a zero risk-free rate. "
               "Sortino uses the standard deviation of negative daily returns.")


state = st.session_state
symbols = list(dict.fromkeys(get_ai_basket(state.basket)))
if state.get("simulation_basket") != state.basket:
    state.simulation_basket = state.basket
    state.simulation_symbols = symbols[:5]
    state.simulation_weights = {}
    state.sim_symbols = state.simulation_symbols
    for symbol in symbols:
        state.pop(f"weight_{symbol}", None)
if "sim_symbols" not in state or any(s not in symbols for s in state.sim_symbols):
    state.sim_symbols = state.simulation_symbols

capital_col, freq_col, compare_col = st.columns([1, 1.25, 1], vertical_alignment="bottom")
capital = capital_col.number_input("Starting capital ($)", min_value=1000, step=1000,
                                   value=state.get("saved_capital", int(DEFAULT_INITIAL_CAPITAL)), key="sim_capital")
frequencies = ["Daily", "Weekly", "Monthly", "Buy and hold"]
frequency = freq_col.selectbox("Rebalance", frequencies, key="sim_frequency",
                               index=frequencies.index(state.get("saved_frequency", DEFAULT_REBALANCE_FREQUENCY)))
compare = compare_col.checkbox(f"Compare with {BENCHMARK_TICKER}", value=state.get("saved_compare", True),
                               key="sim_compare")
state.saved_capital, state.saved_frequency, state.saved_compare = capital, frequency, compare
selected = st.multiselect("Holdings", symbols, key="sim_symbols")
state.simulation_symbols = selected
if not selected:
    st.info("Choose one or more stocks to simulate a portfolio.")
    st.stop()

inputs = allocation_editor(selected, state.simulation_weights)
state.simulation_weights = inputs.to_dict()
if not inputs.sum():
    st.info("Enter a positive weight or choose Equal weights in Edit weights.")
    st.stop()
weights = inputs[inputs > 0] / inputs.sum()
tickers = list(weights.index)
with st.spinner("Simulating portfolio performance…"):
    prices = fetch_ohlcv(tickers + ([BENCHMARK_TICKER] if compare else []),
                         state.start_date, state.end_date + timedelta(days=1))
    close = pd.DataFrame({t: f.Close for t, f in prices.items() if "Close" in f}).sort_index()
    close = close.where(close > 0).dropna(axis=1, how="all")
    missing = [s for s in tickers if s not in close]
    if missing:
        st.warning("Missing prices for " + ", ".join(missing) + ". Remove these holdings or change the dates.")
        st.stop()
    holdings = close[tickers].dropna()
    if not holdings.empty:
        state.scope_note = f"Latest shared close · {holdings.index[-1]:%d %b %Y}"
    if len(holdings) < 2:
        st.info("Select a longer range with at least two shared closing prices.")
        st.stop()
    returns = log_returns(holdings)
    nav = simulate_portfolio_nav(returns, weights, capital, frequency)
    metrics = compute_metrics(nav, capital)
    # Both curves start at the same close. Keep day one out of the return count.
    path = pd.concat([pd.Series([capital], index=holdings.index[:1]), nav])
    market = None
    benchmark_metrics = None
    if compare and BENCHMARK_TICKER in close:
        base = close[BENCHMARK_TICKER].reindex(path.index)
        if base.notna().all():
            market = capital * base / base.iloc[0]
            benchmark_metrics = compute_metrics(market.iloc[1:], capital)

with st.container(key="research_summary"):
    a, b, c, d = st.columns(4)
    a.metric("Final value", fmt_dollar(path.iloc[-1], 0))
    b.metric("Total return", fmt_pct(metrics["total_return"]))
    if benchmark_metrics:
        gap = (metrics["total_return"] - benchmark_metrics["total_return"]) * 100
        c.metric(f"vs {BENCHMARK_TICKER}", f"{gap:+.2f} pp", help="Total return difference in percentage points.")
    else:
        c.metric("Sharpe ratio", fmt_ratio(metrics["sharpe"]))
    d.metric("Max drawdown", fmt_pct(metrics["max_drawdown"]))

plot, allocation = st.columns([2.2, 1], gap="medium")
with plot:
    st.subheader("Portfolio performance")
    view = st.segmented_control("Measure", ["Value", "Return"], default="Value",
                                key="sim_view", label_visibility="collapsed")
    paths = {"Portfolio": path}
    if market is not None:
        paths[BENCHMARK_TICKER] = market
    elif compare:
        st.caption(f"{BENCHMARK_TICKER} unavailable for one or more portfolio dates.")
    if view == "Return":
        paths = {k: v / capital - 1 for k, v in paths.items()}
    st.plotly_chart(series_chart(paths, percent=view == "Return"), width="stretch", theme=None)
    st.caption(f"{path.index[0]:%d %b %Y} – {path.index[-1]:%d %b %Y} · "
               f"{len(returns):,} return observations · Adjusted closes, no trading costs or taxes")
with allocation, st.container(key="allocation", gap="small"):
    st.subheader("Target weights")
    st.caption(f"{len(weights)} holdings · {frequency}")
    value_rows(weights.sort_values(ascending=False), weights=True)
    if not np.isclose(inputs.sum(), 100):
        st.caption(f"Scaled from {inputs.sum():.2f}% to 100%.")
    st.caption(f"Sharpe {fmt_ratio(metrics['sharpe'])} · Volatility {fmt_pct(metrics['volatility'], 1, sign=False)}")

with st.expander("All performance and risk metrics"):
    metric_table(metrics, benchmark_metrics)
st.divider()
st.subheader("Drawdown")
st.caption("Percentage below the highest portfolio value reached so far.")
drawdown = path / path.cummax() - 1
st.plotly_chart(series_chart({"Drawdown": drawdown}, percent=True, height=240, drawdown=True),
                width="stretch", theme=None)
st.subheader("Monthly returns")
monthly = build_monthly_returns_matrix(path)
st.caption("The first and last months use only the dates included in the simulation.")
st.plotly_chart(matrix_chart(monthly, max(.05, np.nanmax(np.abs(monthly.values)))),
                key="monthly_grid", theme=None, width="stretch")
