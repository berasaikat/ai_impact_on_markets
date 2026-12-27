"""Check the event comparison against known market-model residuals."""
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from components.car_chart import car_chart
from features.returns import event_car_paths, event_position, multi_event_car, summarize_car


def test_comparison_matches_model_and_basket():
    index = pd.bdate_range("2024-01-01", periods=200)
    market = pd.Series(np.sin(np.arange(len(index))) * .01, index=index)
    stock = .001 + 1.5 * market
    events = [{"date": str(index[150].date()), "label": "Announcement"}]
    a, b = stock.copy(), stock.copy()
    a.iloc[150] += .03
    b.iloc[152] -= .01
    incomplete = stock.drop(index[149])
    stocks = {"A": a, "B": b, "Missing": incomplete}
    paths = event_car_paths(stocks, market, events, (-5, 5))
    assert paths.columns.get_level_values("ticker").tolist() == ["A", "B"]
    assert paths.index.tolist() == list(range(-5, 6))
    avg, ci = summarize_car(paths)
    assert avg.CAAR.iloc[5] == pytest.approx(.015)
    assert avg.CAAR.iloc[-1] == pytest.approx(.01)
    assert ci.CI_upper.iloc[-1] == pytest.approx(.01 + 1.96 * .02)
    for result, expected in zip(multi_event_car(stocks, market, events, (-5, 5)), (avg, ci)):
        pd.testing.assert_frame_equal(result, expected)

    comparison = paths.droplevel(["date", "event"], axis=1)["A"]
    fig = car_chart(avg, ci, comparison=comparison)
    lines = {trace.name: trace for trace in fig.data}
    assert lines["A"].y[-1] == pytest.approx(.03)
    assert lines["Basket average"].y[-1] == pytest.approx(.01)
    assert lines["A"].line.dash != lines["Basket average"].line.dash
    assert "95% CI" in lines


def test_weekend_uses_next_session_and_short_history_is_excluded():
    index = pd.bdate_range("2024-01-01", periods=200)
    market = pd.Series(np.arange(200) / 10000, index=index)
    sunday = index[150] - pd.Timedelta(days=1)
    assert sunday.dayofweek == 6
    assert event_position(index, str(sunday.date())) == 150
    events = [{"date": str(sunday.date()), "label": "Weekend"},
              {"date": str(index[-2].date()), "label": "Too recent"}]
    paths = event_car_paths({"A": market.copy()}, market, events, (-10, 10))
    assert paths.shape == (21, 1)
    avg, ci = summarize_car(paths)
    assert not any(trace.name == "95% CI" for trace in car_chart(avg, ci).data)


def test_study_controls(monkeypatch):
    import data
    from streamlit.testing.v1 import AppTest

    def prices(tickers, start, end):
        index = pd.bdate_range(start, end, inclusive="left")
        rng = np.random.default_rng(9)
        return {ticker: pd.DataFrame({"Close": 100 + rng.normal(size=len(index)).cumsum()}, index=index)
                for ticker in tickers}

    monkeypatch.setattr(data, "fetch_ohlcv", prices)
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=25)
    app.session_state["start_date"] = date(2025, 4, 1)
    app.session_state["end_date"] = date(2025, 6, 30)
    app.session_state["basket"] = "AI Pure-Play"
    app.switch_page("pages/2_event_study.py").run()
    assert not app.exception
    event = app.session_state["study_ids"]
    app.button(key="study_compare_MSFT").click().run()
    assert app.session_state["study_focus"] == "MSFT"
    app.button(key="window_10").click().run()
    assert not app.exception
    assert app.metric[1].label == "CAAR at t=+10"
    assert app.session_state["study_ids"] == event
    assert app.session_state["study_focus"] == "MSFT"
    app.slider(key="study_day_input").set_value(13).run()
    assert app.metric[1].label == "CAAR at t=+13"
    app.button(key="study_reset").click().run()
    assert app.session_state["study_focus"] is None
    assert app.session_state["study_days"] == 13
    app.button(key="window_5").click().run()
    assert app.metric[1].label == "CAAR at t=+5"
    selector = app.multiselect(key="study_event_input")
    selector.select(selector.options[1]).run()
    assert not app.exception
    assert len(app.session_state["study_ids"]) == 2
    assert app.dataframe[0].value.shape[0] == 2
    assert not app.error
