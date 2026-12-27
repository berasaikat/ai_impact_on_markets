"""Interactive controls and results for the Strata event study."""
from datetime import date
from html import escape

import plotly.graph_objects as go
import streamlit as st

from components.car_chart import car_chart
from components.layout import illustration_uri
from components.overview import sparkline
from components.theme import CHART, EVENT_COLORS, PINE, RULE, RUST
from config import BENCHMARK_TICKER
from features.returns import summarize_car
from features.volatility import realized_vol
from utils.formatting import fmt_pct


def set_days(days):
    st.session_state.study_day_input = days


def window_controls():
    state = st.session_state
    if "study_day_input" not in state:
        state.study_day_input = state.get("study_days", 5)
    with st.container(horizontal=True, vertical_alignment="center", key="study_window"):
        st.caption("Trading days around the event")
        for days in (5, 10):
            active = state.study_day_input == days
            st.button(f"±{days} days", key=f"window_{days}",
                      type="primary" if active else "secondary", on_click=set_days, args=(days,))
        with st.popover("Custom", icon=":material/tune:"):
            st.slider("Trading days on either side", 5, 20, key="study_day_input")
    state.study_days = state.study_day_input
    return state.study_days


def study_header(events, days):
    first = events[0]
    category = first["category"]
    title = first["label"] if len(events) == 1 else f"{len(events)} announcements"
    when = date.fromisoformat(first["date"]).strftime("%d %B %Y")
    if len(events) > 1:
        when = "Multiple events"
    st.html(
        f'<div class="study-banner"><div class="study-art" style="background-color:{EVENT_COLORS[category]};'
        f'background-image:url({illustration_uri(category)})"></div>'
        f'<div><div class="strata-kicker">{when}</div><h2>{escape(title)}</h2>'
        f'<div class="strata-detail">±{days} trading days · {BENCHMARK_TICKER} market model</div></div></div>'
    )


def focus_stock(symbol):
    st.session_state.study_focus = symbol


def stock_list(stocks, focus, days):
    with st.container(key="rankings"):
        st.subheader(f"By stock · day +{days}")
        for symbol, value in stocks.loc[days].sort_values(ascending=False).items():
            label, trend, change = st.columns([1, 1.3, 1], vertical_alignment="center")
            color = PINE if value >= 0 else RUST
            label.button(symbol, key=f"study_compare_{symbol}", on_click=focus_stock,
                         args=(symbol,), type="primary" if focus == symbol else "tertiary",
                         disabled=len(stocks.columns) == 1,
                         help=f"Compare {symbol} with the basket")
            trend.html(sparkline(stocks[symbol], color))
            change.html(f'<div class="strata-value" style="color:{color}">{fmt_pct(value, 1)}</div>')


def study_results(paths, events, days, show_individual):
    averages, ci = summarize_car(paths)
    mean = averages.set_index("day_offset")["CAAR"]
    interval = ci.set_index("day_offset").loc[0]
    single = len(events) == 1
    focus = st.session_state.get("study_focus") if single else None
    comparison = None
    if single:
        stocks = paths.droplevel(["date", "event"], axis=1)
        if focus in stocks and len(stocks.columns) > 1:
            comparison = stocks[focus]
        else:
            focus = None
        chart, ranks = st.columns([1.85, 1], gap="medium")
        with ranks:
            stock_list(stocks, focus, days)
    else:
        chart = st.container()

    with chart:
        st.subheader("Cumulative abnormal return")
        if comparison is not None:
            gap = (comparison.loc[days] - mean.loc[days]) * 100
            st.write(f"**{focus} {fmt_pct(comparison.loc[days])}** · "
                     f"Basket {fmt_pct(mean.loc[days])} · {gap:+.2f} percentage points at day +{days}")
            st.button("Back to basket", icon=":material/arrow_back:", key="study_reset",
                      on_click=focus_stock, args=(None,), type="tertiary")
        elif single and paths.shape[1] > 1:
            st.caption("Select a stock to compare its return with the basket average.")
        elif single:
            st.caption("Add a second stock to compare against the basket. A confidence band needs two or more stocks.")
        else:
            st.caption(f"Average across {paths.shape[1]} complete stock–event pairs.")
        individuals = []
        if show_individual:
            for (when, label, ticker), series in paths.items():
                if ticker != focus:
                    individuals.append(series.rename(f"{ticker} · {label} · {when}"))
        fig = car_chart(averages, ci, show_individual=show_individual,
                        individual_cars=individuals, comparison=comparison)
        st.plotly_chart(fig, theme=None, width="stretch", config={"displayModeBar": False})

    note = "Abnormal return is the stock’s log return minus the return predicted by the market model."
    if comparison is not None:
        note += " The basket average includes the selected stock."
    if paths.shape[1] > 1:
        note += " The shaded 95% band is approximate. Overlaps and co-movement can narrow it artificially."
    st.caption(note)
    st.subheader("Basket statistics")
    metrics = st.columns(4)
    metrics[0].metric("CAAR at t=0", fmt_pct(mean.loc[0]))
    metrics[1].metric(f"CAAR at t=+{days}", fmt_pct(mean.loc[days]))
    metrics[2].metric("Pre-event CAR (−5 to −1)", fmt_pct(mean.loc[-1] - mean.get(-6, 0)))
    metrics[3].metric("CI width at t=0", fmt_pct(interval.CI_upper - interval.CI_lower, sign=False))


def volatility_chart(result, returns, market, days):
    """Use the same valid stock-event pairs and calendar as the CAR chart."""
    fig = go.Figure()
    values = {}
    paths = result.paths
    for ticker in paths.columns.unique("ticker"):
        rv = realized_vol(returns[ticker].to_frame(ticker), window=21, annualize=True)
        series = rv[ticker + "_RVol"].reindex(market.index)
        pairs = paths.xs(ticker, axis=1, level="ticker")
        positions = [result.sessions[key] for key in pairs]
        values[ticker] = [
            sum(series.iloc[pos-days:pos+days+1].mean() for pos in positions) / len(positions),
            sum(series.iloc[result.estimation[key]].mean() for key in pairs) / len(positions),
        ]
    for i, (label, color) in enumerate([("Event window", RUST), ("Estimation window", PINE)]):
        fig.add_bar(x=list(values), y=[v[i] for v in values.values()], name=label, marker_color=color)
    fig.update_layout(**CHART, height=320, margin=dict(l=0, r=0, t=10, b=0),
                      legend=dict(orientation="h", y=1.02, yanchor="bottom"))
    fig.update_yaxes(tickformat=".1%", gridcolor=RULE)
    st.plotly_chart(fig, theme=None, width="stretch")
