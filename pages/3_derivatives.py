"""Explore current option expiries and compare IV with realised volatility."""
from datetime import date, timedelta

import numpy as np
import pandas as pd
import streamlit as st

from components.iv_surface import atm_quote, iv_smile, iv_surface_3d, ratio_chart, realised_chart
from components.overview import sparkline
from components.theme import PINE
from config import REALIZED_VOL_WINDOW
from data import fetch_all_expiries, fetch_ohlcv, fetch_options_chain, get_ai_basket
from data.options_loader import iv_matrix_from_chains, put_call_stats
from features.returns import log_returns
from features.volatility import realized_vol
from utils.formatting import fmt_dollar, fmt_pct, fmt_ratio


def select_expiry(value):
    st.session_state.option_expiry = value


def format_expiry(value):
    return date.fromisoformat(value).strftime("%d %b %Y")


def options_history(symbol, start, end):
    """Keep the current reference independent of the requested history dates."""
    today = date.today()
    # Allow enough warm-up for the rolling volatility at the start of the range.
    since = min(start, today) - timedelta(days=REALIZED_VOL_WINDOW * 3)
    frame = fetch_ohlcv([symbol], since, today + timedelta(days=1)).get(symbol)
    if frame is None or "Close" not in frame or frame.Close.dropna().empty:
        return np.nan, None, np.nan, pd.Series(dtype=float)
    close = frame.Close.dropna().sort_index()
    vol = realized_vol(log_returns(close.to_frame()), window=REALIZED_VOL_WINDOW).iloc[:, 0]
    latest_vol = vol.get(close.index[-1], np.nan)
    return float(close.iloc[-1]), close.index[-1], latest_vol, vol.loc[str(start):str(end)]


def expiry_list(dates, selected, matrix, quotes):
    with st.container(key="expiry_list", gap="small"):
        st.subheader("By expiry")
        st.html('<div class="expiry-labels"><span>Expiry date</span><span>Smile</span><span>ATM IV</span></div>')
        for value in dates:
            label, trend, number = st.columns([1.6, 1, 1], vertical_alignment="center", gap="small")
            label.button(format_expiry(value), key=f"choose_{value}",
                         type="primary" if value == selected else "tertiary",
                         on_click=select_expiry, args=(value,))
            if value in matrix:
                series = matrix[value].dropna()
                if len(series) > 1:
                    trend.html(sparkline(series, PINE))
            number.html(f'<div class="strata-value">{fmt_pct(quotes[value][1], 1, sign=False)}</div>')


state = st.session_state
today = date.today()
start = state.get("start_date", date(2022, 1, 1))
end = state.get("end_date", today)
symbols = list(dict.fromkeys(get_ai_basket(state.get("basket", "AI Pure-Play"))))
previous = state.get("derivatives_ticker", state.get("last_stock"))
if state.get("option_ticker") not in symbols:
    state.option_ticker = previous if previous in symbols else symbols[0]

with st.sidebar:
    st.caption("DERIVATIVES")
    limit = st.slider("Expiries on surface", 3, 10, value=6, key="option_limit")
    show_context = st.checkbox("Show volatility and put–call charts", value=True)

symbol_col, expiry_col, strikes_col = st.columns([1, 1.4, 1.3])
ticker = symbol_col.selectbox("Underlying", symbols, key="option_ticker")
state.derivatives_ticker = ticker
expiries = fetch_all_expiries(ticker)
if not expiries:
    st.info(f"No option expiries available for {ticker}. Choose another stock or refresh the data.")
    st.stop()

if state.get("option_expiry") not in expiries:
    saved = state.get("derivatives_expiry")
    state.option_expiry = saved if saved in expiries else expiries[0]
expiry = expiry_col.selectbox("Selected expiry", expiries, key="option_expiry", format_func=format_expiry)
state.derivatives_expiry = expiry
width = strikes_col.selectbox("Strikes around spot", [10, 20, 40, 60], index=1,
                              format_func=lambda value: f"±{value}%", key="strike_width")

# A distant selection replaces the last nearby expiry, keeping the chart bounded.
dates = expiries[:limit]
if expiry not in dates:
    dates[-1] = expiry
with st.spinner(f"Loading {ticker} options…"):
    spot, as_of, rv, history = options_history(ticker, start, end)
    if as_of is not None:
        state.scope_note = f"{ticker} close · {as_of:%d %b %Y}"
    chains = {value: fetch_options_chain(ticker, value) for value in dates}
    raw = iv_matrix_from_chains(chains, spot)
    ratios = {value: put_call_stats(*pair) for value, pair in chains.items()}
    quotes = {value: atm_quote(raw, value, spot) for value in dates}

matrix = raw
if np.isfinite(spot):
    matrix = raw.loc[np.abs(raw.index - spot) <= spot * width / 100]
matrix = matrix.dropna(axis=1, how="all").dropna(how="all")
strike, iv = quotes[expiry]
ratio, basis = ratios[expiry]
spread = (iv - rv) * 100

with st.container(key="option_summary"):
    a, b, c, d, e = st.columns(5)
    a.metric(f"{ticker} close", fmt_dollar(spot))
    b.metric("ATM IV", fmt_pct(iv, 1, sign=False), help="Mean implied volatility at the strike nearest the latest close.")
    c.metric(f"{REALIZED_VOL_WINDOW}d realised", fmt_pct(rv, 1, sign=False), help="Annualised volatility of daily log returns.")
    d.metric("IV − realised", f"{spread:+.1f} pp" if np.isfinite(spread) else "—",
             help="Difference in percentage points.")
    e.metric("Put–call ratio", fmt_ratio(ratio), help=f"Put activity divided by call activity. Basis · {basis}.")

if as_of is not None:
    st.caption(f"ATM strike · {fmt_dollar(strike)}  /  "
               f"Put–call basis · {basis.lower()}")
else:
    st.caption("No recent close available. Showing all quoted strikes without an ATM reference.")

chart, terms = st.columns([2, 1], gap="medium")
with terms:
    expiry_list(dates, expiry, matrix, quotes)

with chart:
    st.subheader("Implied volatility")
    mode = st.segmented_control("Chart view", ["Surface", "Smile", "Both"], default="Surface",
                                label_visibility="collapsed", key="option_view") or "Surface"
    can_surface = len(matrix.index) >= 2 and (matrix.count() >= 2).sum() >= 2
    if mode in ("Surface", "Both"):
        if can_surface:
            fig = iv_surface_3d(matrix, ticker, selected=expiry)
            st.plotly_chart(fig, theme=None, width="stretch", config={"displaylogo": False})
            st.caption("The dark line marks the selected expiry. The plane shows mean IV. "
                       "Gaps between strikes are interpolated for display.")
        else:
            st.info("The surface needs at least two expiries with multiple strikes. Try a wider strike range.")
    if mode in ("Smile", "Both") or not can_surface:
        st.caption(f"Volatility smile · {format_expiry(expiry)}")
        if expiry in matrix:
            st.plotly_chart(iv_smile(matrix, expiry, ticker, spot=spot), theme=None, width="stretch")
        else:
            st.info("No quotes in this strike range for the selected expiry. Try another expiry or widen the range.")
    elif expiry not in matrix:
        st.info("The selected expiry has no strikes in this range. Only other expiries are shown.")

if show_context:
    st.divider()
    left, right = st.columns(2, gap="medium")
    with left:
        st.subheader("Realised volatility")
        st.caption("The date range controls realised history. The dashed line is the current expiry’s ATM IV.")
        if history.empty:
            st.info("Insufficient price history for the selected dates.")
        else:
            st.plotly_chart(realised_chart(history, iv), theme=None, width="stretch")
    with right:
        st.subheader("Put–call ratio by expiry")
        st.caption("Dark green marks the selected expiry. The dotted line marks equal put and call activity.")
        if any(np.isfinite(v) for v, _ in ratios.values()):
            st.plotly_chart(ratio_chart(ratios, expiry), theme=None, width="stretch")
        else:
            st.info("No put–call ratios available.")

with st.expander(f"Option chain · {ticker} · {format_expiry(expiry)}", on_change="rerun") as panel:
    if panel.open:
        for side, frame in zip(("Calls", "Puts"), chains[expiry]):
            st.subheader(side)
            if frame.empty:
                st.info(f"No {side.lower()} available for this expiry.")
            else:
                st.dataframe(frame, hide_index=True, width="stretch")
