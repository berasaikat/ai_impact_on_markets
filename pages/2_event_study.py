"""Compare stock and basket abnormal returns around AI announcements."""
from datetime import date, timedelta

import pandas as pd
import streamlit as st

from components.car_chart import caar_bar_chart
from components.study import study_header, study_results, volatility_chart, window_controls
from components.study_checks import calendar_notes, robustness
from config import BENCHMARK_TICKER, ESTIMATION_WINDOW
from data import fetch_ohlcv, get_ai_basket, get_ai_events
from features.overview import event_id, events_in_range, suggested_event
from features.event_study import StudyCalendar
from features.returns import log_returns
from utils.formatting import fmt_pct

state = st.session_state
start = state.get("start_date", date(2022, 1, 1))
end = state.get("end_date", date.today())
basket = state.get("basket", "AI Pure-Play")

if state.get("study_from_timeline"):
    st.page_link("pages/events.py", label="Back to events", icon=":material/arrow_back:")
else:
    st.page_link("pages/1_overview.py", label="Back to overview", icon=":material/arrow_back:")

available = events_in_range(get_ai_events(), start, end)
if not available:
    st.info("No announcements in this range. Widen the dates to run a study.")
    st.stop()

catalogue = {event_id(e): e for e in available}
defaults = [key for key in state.get("study_ids", []) if key in catalogue]
if not defaults:
    defaults = [event_id(suggested_event(available, state.get("study_days", 5)))]

universe = list(dict.fromkeys(get_ai_basket(basket)))
stocks = [t for t in state.get("study_tickers", []) if t in universe]
with st.sidebar:
    st.caption("EVENT STUDY")
    selected = st.multiselect("Select events", list(catalogue), default=defaults, key="study_event_input")
    tickers = st.multiselect("Tickers for averaging", universe, default=stocks or universe[:5],
                             key="study_stock_input")
    show_individual = st.checkbox("Show individual CARs", value=False)
state.study_ids = selected
events = [catalogue[key] for key in selected]
state.study_events = [e["label"] for e in events]
state.study_tickers = tickers
if not events or not tickers:
    st.info("Select at least one announcement and one stock in the sidebar.")
    st.stop()

days = window_controls()
study_header(events, days)
dates = [date.fromisoformat(e["date"]) for e in events]
# Fetch a fixed buffer for every supported window so changing days reuses the cache.
price_start = min(dates) - timedelta(days=3 * 366 + 2 * abs(ESTIMATION_WINDOW[0]) + 40)
price_end = min(max(dates) + timedelta(days=72), date.today() + timedelta(days=1))
with st.spinner("Calculating abnormal returns…"):
    prices = fetch_ohlcv([*tickers, BENCHMARK_TICKER], price_start, price_end)
    benchmark_frame = prices.get(BENCHMARK_TICKER, pd.DataFrame())
    if "Close" not in benchmark_frame or benchmark_frame.Close.count() < 2:
        st.error(f"{BENCHMARK_TICKER} prices are unavailable. Refresh the data to retry.")
        st.stop()
    closes = benchmark_frame.Close.dropna().sort_index()
    market = log_returns(closes.to_frame())["Close"].dropna()
    returns = {
        ticker: log_returns(frame[["Close"]].reindex(closes.index))["Close"].dropna()
        for ticker, frame in prices.items() if ticker in tickers and "Close" in frame
    }
    calendar = StudyCalendar(returns, market, get_ai_events())
    result = calendar.study(events, (-days, days))
    paths = result.paths

if paths.empty:
    st.warning("No complete windows for this selection. Try fewer trading days or an earlier event. "
               "Each stock also needs price history before the announcement to estimate the market model.")
    st.stop()

last_session = max(result.sessions[pair[:2]] for pair in paths.columns) + days
state.scope_note = f"Study through · {calendar.index[last_session]:%d %b %Y}"
expected = len(tickers) * len(events)
if paths.shape[1] < expected:
    excluded = [f"{ticker} · {event_id(event)}" for event in events for ticker in tickers
                if (event["date"], event["label"], ticker) not in paths.columns]
    with st.expander(f"Missing history or incomplete windows · {len(excluded)} of {expected} pairs excluded"):
        st.text("\n".join(excluded))

calendar_notes(calendar, result, events, days)
study_results(paths, events, days, show_individual)

if len(events) > 1:
    st.subheader("Average abnormal returns by event")
    by_event = paths.T.groupby(level=["date", "event"], sort=False).mean()
    comparison = {f"{label} · {when}": row[5] for (when, label), row in by_event.iterrows()}
    left, right = st.columns(2)
    left.plotly_chart(caar_bar_chart(comparison, title="Cumulative average at day +5"),
                      theme=None, width="stretch")
    right.dataframe([
        {"Event": label, "Date": when, "Day 0": fmt_pct(row[0]),
         "Day +5": fmt_pct(row[5]), f"Day +{days}": fmt_pct(row[days])}
        for (when, label), row in by_event.iterrows()
    ], hide_index=True, width="stretch")

robustness(calendar, result, days)
st.subheader("Realised volatility")
st.caption("Average annualised 21-day volatility during each period.")
volatility_chart(result, returns, calendar.market, days)
