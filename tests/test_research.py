"""Research page interactions with deterministic prices and news."""
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import config
import data
from components.heatmap import sector_return_heatmap
from components.news import headline_rows
from features.portfolio import build_monthly_returns_matrix, compute_metrics, simulate_portfolio_nav


def sample_news(query, start, end, page_size):
    dates = pd.bdate_range(start, end)[-24:]
    return pd.DataFrame([
        dict(publishedAt=dt.date(), title="AI excellent growth" if i % 3 else "AI faces severe losses",
             source="Market desk", description="Chip manufacturers report earnings",
             url="https://example.org/story")
        for i, dt in enumerate(dates)
    ]).set_index("publishedAt")


@pytest.fixture
def app(monkeypatch):
    def prices(tickers, start, end):
        dates = pd.bdate_range(start, end, inclusive="left")
        rng = np.random.default_rng(4)
        return {t: pd.DataFrame({"Close": 100 + rng.normal(size=len(dates)).cumsum()}, index=dates)
                for t in tickers}

    monkeypatch.setattr(data, "fetch_ohlcv", prices)
    monkeypatch.setattr(config, "NEWS_API_KEY", "fixture")
    monkeypatch.setattr(data, "fetch_headlines", sample_news)
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=25)
    app.session_state["start_date"] = date(2024, 1, 1)
    app.session_state["end_date"] = date(2025, 6, 30)
    app.session_state["basket"] = "AI Pure-Play"
    return app


def test_sector(app):
    app.switch_page("pages/4_sector_heatmap.py").run()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 3
    app.selectbox(key="beta_benchmark").select("QQQ").run()
    assert any("vs QQQ" in h.value for h in app.subheader)
    app.multiselect(key="beta_focus_AI Pure-Play").set_value([]).run()
    assert not app.exception and len(app.get("plotly_chart")) == 2


def test_missing_returns_are_blank():
    returns = pd.DataFrame({"A": [.1, .1], "B": [np.nan, np.nan]}, index=pd.date_range("2025-01-02", periods=2))
    fig = sector_return_heatmap(returns, {"A": "Adjacent", "B": "Pure-play"})
    assert fig.data[0].z[0, 0] == pytest.approx(np.expm1(.2))
    assert np.isnan(fig.data[0].z[1, 0])


def test_headlines_and_lag(app):
    app.switch_page("pages/5_sentiment.py").run()
    assert not app.exception and len(app.get("plotly_chart")) == 2
    assert app.metric[0].value == "24"
    app.slider(key="news_lag").set_value(-3).run()
    assert app.metric[-1].label.endswith("-3")
    app.text_input(key="news_search").input("losses").run()
    assert any("8 of 24" in c.value for c in app.caption)
    app.text_input(key="news_query").input("").run()
    assert not app.exception and len(app.get("plotly_chart")) == 1


def test_headline_markup():
    row = pd.DataFrame([dict(title="<test>", source="A&B", url="javascript:alert(1)",
                             publishedAt=date.today(), vader_compound=.2)])
    html = headline_rows(row)
    assert "javascript:" not in html and "&lt;test&gt;" in html and "A&amp;B" in html


def test_no_news_key(app, monkeypatch):
    monkeypatch.setattr(config, "NEWS_API_KEY", "")
    app.switch_page("pages/5_sentiment.py").run()
    assert not app.exception and "NEWS_API_KEY" in app.info[0].value
    assert len(app.get("plotly_chart")) == 1


@pytest.mark.parametrize("freq,final", [("Daily", 112.5), ("Weekly", 112.5), ("Monthly", 112.5),
                                        ("Buy and hold", 100)])
def test_weight_drift_and_rebalancing(freq, final):
    returns = pd.DataFrame({"A": np.log([2., .5]), "B": [0., 0.]},
                           index=pd.to_datetime(["2025-01-31", "2025-02-03"]))
    nav = simulate_portfolio_nav(returns, pd.Series({"A": 30, "B": 30}), 100, freq)
    assert list(nav) == pytest.approx([150, final])


def test_starting_value_and_first_month():
    path = pd.Series([100., 90., 99.], index=pd.to_datetime(["2025-01-30", "2025-01-31", "2025-02-03"]))
    metrics = compute_metrics(path.iloc[1:], 100)
    assert metrics["max_drawdown"] == pytest.approx(-.1)
    assert metrics["calmar"] < 0
    assert list(build_monthly_returns_matrix(path).iloc[0, :2]) == pytest.approx([-.1, .1])


def test_simulator(app):
    app.switch_page("pages/6_simulator.py").run()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 3
    assert list(app.dataframe[0].value.columns) == ["Metric", "Portfolio", "SPY"]
    app.number_input(key="weight_NVDA").set_value(60.).run()
    app.button(key="weights_normalise").click().run()
    assert app.number_input(key="weight_NVDA").value == pytest.approx(100 * 60 / 140, abs=.01)
    app.checkbox(key="sim_compare").uncheck().run()
    assert not app.exception and len(app.dataframe[0].value.columns) == 2
    app.multiselect(key="sim_symbols").set_value([]).run()
    assert not app.exception and len(app.get("plotly_chart")) == 0
    app.multiselect(key="sim_symbols").set_value(["NVDA"]).run()
    assert not app.exception and len(app.get("plotly_chart")) == 3
    app.session_state["basket"] = "AI Adjacent"
    app.run()
    assert not app.exception and "NVDA" not in app.multiselect(key="sim_symbols").value


def test_unavailable_holding(app, monkeypatch):
    monkeypatch.setattr(data, "fetch_ohlcv", lambda *args: {})
    app.switch_page("pages/6_simulator.py").run()
    assert not app.exception and "Missing prices" in app.warning[0].value
    assert not app.get("plotly_chart")


def test_empty_sector(app, monkeypatch):
    monkeypatch.setattr(data, "fetch_ohlcv", lambda *args: {})
    app.switch_page("pages/4_sector_heatmap.py").run()
    assert not app.exception and "No stock returns" in app.info[0].value


def test_news_without_prices(app, monkeypatch):
    monkeypatch.setattr(data, "fetch_ohlcv", lambda *args: {})
    app.switch_page("pages/5_sentiment.py").run()
    assert not app.exception and app.metric[0].value == "24"
    assert app.metric[-1].value == "—" and len(app.get("plotly_chart")) == 1
