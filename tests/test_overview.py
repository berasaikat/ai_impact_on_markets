"""Deterministic overview and navigation tests without provider access."""
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from features.overview import events_in_range, featured_events, period_returns, zoom_periods
from components.candlestick import annotated_candlestick, price_window
from components.date_range import preset_ranges


def test_date_presets():
    bounds = preset_ranges(date(2024, 5, 31))
    assert bounds["Past 3 months"] == (date(2024, 2, 29), date(2024, 5, 31))
    assert bounds["Past month"][0] == date(2024, 4, 30)
    assert bounds["Year to date"][0] == date(2024, 1, 1)
    assert bounds["All history"][0] == date(2022, 1, 1)
    assert preset_ranges(date(2024, 2, 29))["Past year"][0] == date(2023, 2, 28)


def open_dates(app):
    # AppTest represents the popover as a block without a click method.
    app.session_state["period_picker"] = True
    app.run()
    assert not app.date_input


def enter_dates(app, start, end, action="Apply"):
    open_dates(app)
    app.session_state["period_picker"] = True
    app.button(key="custom_dates").click().run()
    app.date_input(key="draft_start").set_value(start)
    app.date_input(key="draft_end").set_value(end)
    app.session_state["period_picker"] = True
    next(b for b in app.button if b.label == action).click().run()
    assert not app.exception


def test_price_ranges_end_at_last_close_and_keep_panels_aligned():
    prices = fake_prices(["NVDA"], "2022-01-01", "2024-06-01")["NVDA"]
    for period, start in [("1M", "2024-04-30"), ("3M", "2024-02-29"),
                          ("6M", "2023-11-30"), ("YTD", "2024-01-01"),
                          ("1Y", "2023-05-31"), ("All", "2022-01-03")]:
        visible = price_window(prices, period)
        pd.testing.assert_frame_equal(visible, prices.loc[start:])
        chart = annotated_candlestick(visible)
        for trace in chart.data:
            assert list(trace.x) == list(visible.index)
    short = prices.tail(10)
    pd.testing.assert_frame_equal(price_window(short, "1M"), short)
    events = [{"date": "2024-03-12"}, {"date": "2024-05-20"}]
    for period, dates in [("1M", {"2024-05-20"}), ("3M", {"2024-03-12", "2024-05-20"})]:
        chart = annotated_candlestick(price_window(prices, period), events)
        assert {(s.xref, s.x0) for s in chart.layout.shapes} == {
            (axis, day) for axis in ("x", "x2") for day in dates
        }


def test_zoom_periods_only_offer_distinct_shorter_windows():
    quarter = pd.bdate_range("2025-04-01", "2025-06-30")
    assert zoom_periods(quarter) == ["1W", "1M"]
    assert zoom_periods(quarter[:2]) == []
    history = pd.bdate_range("2022-01-01", "2025-08-29")
    assert zoom_periods(history) == ["1W", "1M", "3M", "6M", "YTD", "1Y"]
    # The trailing month and YTD both start on the first January session.
    january = pd.bdate_range("2024-01-01", "2025-01-31").difference([pd.Timestamp("2024-12-31")])
    assert "YTD" not in zoom_periods(january)


def test_common_dates_and_weights():
    data = {"A": pd.DataFrame({"Close": [1, 2, 3, 4]}),
            "B": pd.DataFrame({"Close": [None, 4, 2, 2]}),
            "SPY": pd.DataFrame({"Close": [4, 5, None, 6]})}
    paths, spy = period_returns(data, ["A", "B", "A", "Missing"], "SPY")
    assert list(paths) == ["A", "B"]
    assert paths.index.tolist() == [1, 3]
    assert list(paths.mean(axis=1)) == [0, .25]
    assert spy.iloc[-1] == pytest.approx(.2)
    paths, spy = period_returns(data, ["A"], "Missing")
    assert spy is None and paths.iloc[-1, 0] == 3
    assert period_returns({}, ["A"], "SPY")[0].empty


def test_event_cards_are_in_range_and_diverse():
    events = [{"date": f"2025-01-0{i}", "category": c} for i, c in enumerate("abaac", 1)]
    selected = events_in_range(events, date(2025, 1, 2), date(2025, 1, 5))
    assert featured_events(selected) == [events[4], events[3], events[1]]
    assert featured_events([]) == []


def fake_prices(tickers, start, end):
    days = pd.bdate_range(start, end, inclusive="left")
    rng = np.random.default_rng(18)
    prices = {}
    for ticker in tickers:
        close = 50 * np.exp(rng.normal(.0004, .012, len(days)).cumsum())
        prices[ticker] = pd.DataFrame(dict(Open=close*.999, Close=close, Low=close*.99,
                                           High=close*1.01, Volume=500), index=days)
    return prices


def test_overview_flow(monkeypatch):
    import data
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(data, "fetch_ohlcv", fake_prices)
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=20).run()
    assert not app.exception
    app.session_state["price_period"] = "1Y"
    enter_dates(app, date(2025, 4, 1), date(2025, 6, 30))
    assert app.session_state["price_period"] == "Full period"
    assert app.session_state["scope_note"] == "Latest shared close · 30 Jun 2025"
    app.button(key="compare_MSFT").click().run()
    assert not app.exception
    assert app.session_state["primary_ticker"] == "MSFT"
    assert any("MSFT metrics · 01 Apr 2025 – 30 Jun 2025" in c.value for c in app.caption)
    assert app.session_state["overview_mode"] == "Stock"
    app.button(key="cover_1").click().run()
    assert not app.exception
    assert app.session_state["study_events"] == ["Gemini 2.5 GA"]
    assert app.session_state["start_date"] == date(2025, 4, 1)
    assert not app.error
    assert app.metric[0].label == "CAAR at t=0"
    app.switch_page("pages/1_overview.py").run()
    assert not app.exception
    assert app.session_state["primary_ticker"] == "MSFT"
    assert app.session_state["overview_mode"] == "Stock"


def test_global_filters(monkeypatch):
    import data
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(data, "fetch_ohlcv", fake_prices)
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=20).run()
    app.selectbox(key="basket_input").select("AI Adjacent").run()
    assert not app.exception
    assert app.session_state["primary_ticker"] == "AVGO"
    assert app.session_state["start_date"] == preset_ranges(date.today())["Past 3 months"][0]
    open_dates(app)
    next(b for b in app.button if b.label == "Past 6 months").click().run()
    start, end = preset_ranges(date.today())["Past 6 months"]
    assert app.session_state["start_date"] == start
    enter_dates(app, date(2025, 4, 1), date(2025, 6, 30), "Cancel")
    assert app.session_state["start_date"] == start
    enter_dates(app, date(2025, 6, 30), date(2025, 4, 1))
    assert app.error and app.session_state["end_date"] == end
    assert app.session_state["start_date"] == start


def test_batched_prices_handle_partial_history(monkeypatch):
    from data import stock_loader

    rows = pd.DataFrame({("X", "Close"): [10, 20], ("Y", "Close"): [None, 33]})
    calls = []

    def download(symbols, **kwargs):
        calls.append(symbols)
        return rows

    monkeypatch.setattr(stock_loader.yf, "download", download)
    prices = stock_loader.fetch_ohlcv.__wrapped__(["X", "Y", "Z", "Y"], "2025-01-01", "2025-01-03")
    assert calls == [["X", "Y", "Z"]]
    assert prices["X"].Close.tolist() == [10, 20]
    assert prices["Y"].Close.tolist() == [33]
    assert prices["Z"].empty


def test_event_timeline(monkeypatch):
    import data
    from streamlit.testing.v1 import AppTest

    monkeypatch.setattr(data, "fetch_ohlcv", fake_prices)
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=25).run()
    app.button(key="view_events").click().run()
    assert not app.exception

    def rows():
        return [button for button in app.button if (button.key or "").startswith("event_")]

    assert len(rows()) == len(events_in_range(data.get_ai_events(), app.session_state["start_date"], date.today()))
    assert [h.value for h in app.header] == sorted([h.value for h in app.header], reverse=True)
    # Start directly on the timeline so AppTest doesn't replay stale widgets
    # from the overview after the programmatic page switch.
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=25)
    app.switch_page("pages/events.py").run()
    app.session_state["event_categories"] = ["Earnings"]
    app.text_input(key="event_search").input("nvda FY26").run()
    next(b for b in app.button if b.label == "Show all dates").click().run()
    assert app.session_state["period_name"] == "All history"
    assert app.session_state["event_search"] == "nvda FY26"
    assert app.session_state["event_categories"] == ["Earnings"]
    total = len(events_in_range(data.get_ai_events(), date(2022, 1, 1), date.today()))
    assert app.session_state["scope_note"] == f"{len(rows())} of {total} announcements"
    app.button(key="clear_events").click().run()
    assert len(rows()) == total
    app.selectbox(key="event_year").select("2025").run()
    app.text_input(key="event_search").input("nvda FY26").run()
    assert len(rows()) == 3
    assert all("Earnings" in row.label for row in rows())
    app.text_input(key="event_search").input("nothing matches").run()
    assert app.info and not rows()
    app.button(key="clear_events").click().run()
    app.text_input(key="event_search").input("Gemini 2.5").run()
    assert len(rows()) == 1
    rows()[0].click().run()
    assert not app.exception
    assert app.session_state["study_events"] == ["Gemini 2.5 GA"]
    assert app.session_state["study_from_timeline"]
    assert app.metric[0].label == "CAAR at t=0"
