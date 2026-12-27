"""Market overview, basket comparison and individual stock research."""
from datetime import timedelta

import plotly.graph_objects as go
import streamlit as st

from components.candlestick import add_event_markers, annotated_candlestick, price_window
from components.date_range import chart_zoom
from components.layout import summary, view_all_events
from components.overview import rankings, returns_chart
from components.theme import CHART, PINE, RULE, RUST
from config import BENCHMARK_TICKER
from data import fetch_ohlcv, fetch_ticker_info, fetch_vix, get_ai_basket, get_ai_events
from features.overview import events_in_range, period_returns
from features.returns import log_returns
from features.volatility import vol_regime
from utils.formatting import fmt_large, fmt_pct, fmt_ratio

state = st.session_state
start, end = state.start_date, state.end_date
universe = list(dict.fromkeys(get_ai_basket(state.basket)))
events = events_in_range(get_ai_events(), start, end)

# Keep the selected stocks when moving between the overview and research pages.
if state.get("overview_basket") != state.basket:
    state.overview_basket = state.basket
    state.overview_stocks = universe[:5]
with st.sidebar:
    st.caption("OVERVIEW")
    selected = st.multiselect("Stocks to compare", universe, default=state.overview_stocks,
                              key=f"stocks_{state.basket}")
    state.overview_stocks = selected
if not selected:
    st.info("Choose at least one stock in the sidebar.")
    view_all_events()
    st.stop()

# The download API treats the upper date as exclusive.
until = end + timedelta(days=1)
with st.spinner("Loading adjusted closing prices…"):
    prices = fetch_ohlcv([*selected, BENCHMARK_TICKER], start, until)
paths, market = period_returns(prices, selected, BENCHMARK_TICKER)
if paths.empty:
    summary("No comparable prices", "Choose a longer range or refresh the data to retry.", events, selected)
    st.stop()

symbols = list(paths)
first, last = paths.index[0], paths.index[-1]
state.scope_note = f"Latest shared close · {last:%d %b %Y}"
period = f"{first:%d %b %Y} – {last:%d %b %Y}"
result = paths.iloc[-1].mean()
subject = "The basket" if len(symbols) > 1 else symbols[0]
verb = "gained" if result >= 0 else "lost"
headline = f"{subject} {verb} {abs(result):.1%}." if abs(result) >= .0005 else f"{subject} was flat."
if market is not None:
    difference = (result - market.iloc[-1]) * 100
    direction = "ahead of" if difference >= 0 else "behind"
    comparison = (f"{abs(difference):.1f} percentage points {direction} {BENCHMARK_TICKER}."
                  if abs(difference) >= .05 else f"In line with {BENCHMARK_TICKER}.")
else:
    comparison = f"{BENCHMARK_TICKER} data unavailable for this period."
summary(headline, comparison, events, symbols)

missing = [s for s in selected if s not in symbols]
if missing:
    st.caption("Excluded for insufficient prices · " + ", ".join(missing))
st.caption(f"{period}  ·  {len(symbols)} of {len(selected)} stocks  ·  Equal starting weights, no rebalancing")
if state.get("primary_ticker") not in symbols:
    saved = state.get("last_stock")
    state.primary_ticker = saved if saved in symbols else symbols[0]
if state.get("overview_mode") not in ("Basket", "Stock", "All stocks"):
    state.overview_mode = state.get("last_mode", "Basket")

chart, table = st.columns([1.8, 1], gap="medium")
with table:
    rankings(paths)
with chart:
    st.subheader("Cumulative return")
    mode = st.segmented_control("Compare", ["Basket", "Stock", "All stocks"],
                                key="overview_mode", label_visibility="collapsed")
    state.last_mode = mode or "Basket"
    st.plotly_chart(returns_chart(paths, market, mode, state.primary_ticker),
                    theme=None, config={"displayModeBar": False})
    if market is not None:
        st.caption(f"{BENCHMARK_TICKER} returned {fmt_pct(market.iloc[-1], 1)} over the same trading dates.")

st.divider()
stock, style, markers = st.columns([1, 1, 1], vertical_alignment="bottom")
ticker = stock.selectbox("Stock details", symbols, key="primary_ticker")
state.last_stock = ticker
chart_type = style.radio("Price chart", ["Candlestick", "Line"], horizontal=True)
show_events = markers.toggle("Show AI events", value=True)

df = prices[ticker].loc[first:last].dropna(subset=["Close"])
st.caption(f"{ticker} metrics · {period}")
daily = log_returns(df[["Close"]])["Close"].dropna()
risk = daily.std()
metrics = st.columns(4)
metrics[0].metric(f"{ticker} return", fmt_pct(paths[ticker].iloc[-1]))
metrics[1].metric("Max drawdown", fmt_pct((df.Close / df.Close.cummax() - 1).min()))
metrics[2].metric("Annual volatility", fmt_pct(risk * 252**.5, sign=False))
metrics[3].metric("Sharpe ratio", fmt_ratio(daily.mean() / risk * 252**.5 if risk > 0 else None))


@st.fragment
def price_chart(frame, symbol, style, announcements):
    candles = style == "Candlestick" and {"Open", "High", "Low", "Volume"} <= set(frame)
    st.subheader(f"{symbol} · {'Price & Volume' if candles else 'Adjusted close'}")
    period = chart_zoom(frame.index, "Price chart range", "price_period")
    visible = price_window(frame, period)
    first_day, last_day = visible.index[0], visible.index[-1]
    markers = events_in_range(announcements, first_day.date(), last_day.date())
    if candles:
        fig = annotated_candlestick(visible, markers, ticker=symbol)
    else:
        fig = go.Figure(go.Scatter(x=visible.index, y=visible.Close, name=symbol,
                                   mode="lines" if len(visible) > 1 else "markers"))
        fig.update_layout(**CHART)
        fig.update_yaxes(gridcolor=RULE)
        fig.update_xaxes(showgrid=False)
        add_event_markers(fig, markers)
    fig.update_layout(title_text=None, margin_t=26)
    st.plotly_chart(fig, theme=None, width="stretch")
    st.caption(f"{first_day:%d %b %Y} – {last_day:%d %b %Y} · {len(visible):,} trading sessions")
    if markers:
        with st.expander(f"AI events in this period ({len(markers)})"):
            st.dataframe(markers, hide_index=True, width="stretch")


price_chart(df, ticker, chart_type, events if show_events else [])

left, right = st.columns([1.35, 1])
with left:
    panel = st.expander("Stock fundamentals", on_change="rerun")
    if panel.open:
        rows = []
        for symbol in symbols:
            info = fetch_ticker_info(symbol) or {}
            rows.append({"Ticker": symbol, "Sector": info.get("sector") or "—",
                         "Beta": fmt_ratio(info.get("beta")), "P/E": fmt_ratio(info.get("trailingPE")),
                         "Market cap": fmt_large(info.get("marketCap"))})
        panel.dataframe(rows, hide_index=True, width="stretch")
with right:
    panel = st.expander("Volatility regimes · VIX", on_change="rerun")
    if panel.open:
        vix = fetch_vix(start, until)
        if vix is None or vix.empty or "VIX" not in vix:
            panel.info("VIX data unavailable.")
        else:
            counts = vol_regime(vix.loc[first:last, "VIX"].dropna()).value_counts()
            counts = counts.reindex(["low", "normal", "high"], fill_value=0)
            fig = go.Figure(go.Bar(x=counts.index, y=counts, marker_color=[PINE, "#B89353", RUST]))
            fig.update_layout(**CHART, height=260, yaxis_title="Trading days", margin=dict(t=10))
            panel.plotly_chart(fig, theme=None)
