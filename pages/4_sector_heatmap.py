"""Compare stock co-movement, relative performance and market sensitivity."""
from datetime import timedelta

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from components.heatmap import correlation_heatmap, sector_return_heatmap
from components.date_range import chart_zoom
from components.research import value_rows
from components.theme import CHART, RULE, RUST
from config import AI_INDEX_TICKER, AI_TICKERS, ALL_TICKERS, BENCHMARK_TICKER, ROLLING_BETA_WINDOW
from data import fetch_ohlcv, get_ai_basket, get_ai_events
from features.beta import beta_change_event, rolling_beta
from features.event_study import event_position
from features.overview import events_in_range, period_start, zoom_periods
from features.returns import log_returns


def event_changes(series, events, sessions):
    rows = []
    for event in events[:5]:
        try:
            reaction = sessions[event_position(sessions, event)].date().isoformat()
        except ValueError:
            continue
        changes = pd.DataFrame([beta_change_event(s, reaction) for s in series.values() if reaction in s.index])
        if changes.empty:
            continue
        paired = changes.dropna(subset=["delta"])
        if not paired.empty:
            rows.append({"Date": event["date"], "Day 0": reaction, "Event": event["label"], "Stocks": len(paired),
                         "Before": paired.pre_beta.mean(), "After": paired.post_beta.mean(),
                         "Change": paired.delta.mean()})
    if rows:
        st.caption("Average beta up to 30 trading days either side of each event, with at least 10 observations per side.")
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch",
                     column_config={k: st.column_config.NumberColumn(format="%.3f")
                                    for k in ("Before", "After", "Change")})
    else:
        st.info("No recent events with sufficient beta history on both sides. Try a longer period.")


state = st.session_state
start, end = state.start_date, state.end_date
universe = list(dict.fromkeys(get_ai_basket(state.basket)))
with st.sidebar:
    st.caption("SECTOR HEATMAP")
    benchmark = st.selectbox("Beta benchmark", [BENCHMARK_TICKER, AI_INDEX_TICKER], key="beta_benchmark")
    window = st.slider("Beta window (trading days)", 20, 120, ROLLING_BETA_WINDOW, key="beta_window")

with st.spinner("Loading stock and benchmark prices…"):
    prices = fetch_ohlcv(list(dict.fromkeys([*ALL_TICKERS, benchmark])), start, end + timedelta(days=1))
    close = pd.DataFrame({t: f.Close for t, f in prices.items() if "Close" in f}).sort_index()
    returns = log_returns(close.ffill(limit=2)).dropna(axis=1, how="all")
stocks = [t for t in universe if t in returns]
if not stocks:
    st.info("No stock returns for these dates. Choose a longer period or refresh the data.")
    st.stop()

shared_dates = close[stocks].dropna().index
state.scope_note = (f"Latest shared close · {shared_dates[-1]:%d %b %Y}"
                    if len(shared_dates) else "No shared closing date")

matrix, ranking = st.columns([2.05, 1], gap="medium")
with matrix:
    st.subheader("Return correlation")
    sample = returns[stocks].dropna(how="all")
    period = chart_zoom(sample.index, "Analysis window", "sector_period")
    if period != "Full period":
        sample = sample.loc[period_start(sample.index[-1], period):]
    sample = sample.dropna(axis=1, how="all")
    if sample.shape[1] < 2 or len(sample) < 2:
        st.info("Choose a longer window to compare at least two return series.")
    else:
        st.plotly_chart(correlation_heatmap(sample), key="correlation_grid", width="stretch", theme=None)
    st.caption(f"{sample.index[0]:%d %b %Y} – {sample.index[-1]:%d %b %Y} · "
               f"{len(sample.columns)} stocks · Pearson correlation of daily log returns. "
               "Hover or tap a cell for its value.")
    missing = [t for t in universe if t not in sample]
    if missing:
        st.caption("No returns in this window · " + ", ".join(missing))

with ranking, st.container(key="sector_ranking", gap="small"):
    st.subheader("Performance")
    ranked = np.expm1(sample.sum(min_count=1)).dropna().sort_values(ascending=False)
    subset = st.segmented_control("Rankings", ["Top & bottom", "All"], default="Top & bottom",
                                  key="sector_rank", label_visibility="collapsed")
    st.caption(f"{period} · Cumulative return")
    if subset == "All" or len(ranked) <= 10:
        value_rows(ranked)
    else:
        value_rows(ranked.head(5), scale=ranked.abs().max())
        st.caption(f"{len(ranked)-10} stocks between groups")
        value_rows(ranked.tail(5), scale=ranked.abs().max())

st.divider()
st.subheader("Returns by period")
scope = st.segmented_control("Stocks", ["Selected basket", "All stocks"], default="Selected basket",
                             label_visibility="collapsed", key="sector_scope")
groups = {s: "Pure-play" if s in AI_TICKERS else "Adjacent" for s in ALL_TICKERS}
show = [t for t in groups if t in returns] if scope == "All stocks" else stocks
trailing = returns[show].dropna(how="all")
periods = [*zoom_periods(trailing.index), "Full period"]
st.caption("Trailing returns through the last available session. Colour saturates at ±50%.")
st.plotly_chart(sector_return_heatmap(trailing, groups, periods), width="stretch", theme=None)

st.divider()
st.subheader(f"Rolling beta vs {benchmark}")
st.caption(f"{window} trading days · The dashed line marks a beta of 1.")
if benchmark not in returns:
    st.info(f"No {benchmark} data available. Select a different benchmark in the sidebar.")
    st.stop()
betas = {}
for symbol in stocks:
    pair = returns[[symbol, benchmark]].dropna()
    if len(pair) >= window:
        beta = rolling_beta(pair[symbol], pair[benchmark], window).dropna()
        if not beta.empty:
            betas[symbol] = beta
if not betas:
    st.info("Shorten the beta window or extend the date range for more overlapping prices.")
    st.stop()
focus = st.multiselect("Stocks on chart", list(betas), default=list(betas)[:4], key=f"beta_focus_{state.basket}")
if focus:
    fig = go.Figure()
    for ticker in focus:
        values = betas[ticker]
        fig.add_scatter(x=values.index, y=values, name=ticker, mode="lines",
                        hovertemplate="%{y:.2f}<extra>%{fullData.name}</extra>")
    fig.add_hline(y=1, line_color=RUST, line_dash="dash", line_width=1)
    fig.update_layout(**CHART, height=360, hovermode="x unified", margin=dict(l=0, r=8, t=10, b=0),
                      legend=dict(orientation="h", y=1.02, yanchor="bottom"))
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(gridcolor=RULE)
    st.plotly_chart(fig, theme=None, width="stretch")
    with st.expander("Beta changes around recent AI events"):
        event_changes({t: betas[t] for t in focus}, events_in_range(get_ai_events(), start, end),
                      returns[benchmark].dropna().index)
else:
    st.info("Select a stock to compare beta and event changes.")
