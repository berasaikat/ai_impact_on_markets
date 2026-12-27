"""Option-chain calculations and expiry selection without network access."""
from datetime import date, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from streamlit.testing.v1 import AppTest

import data
from components.iv_surface import atm_quote, iv_smile, iv_surface_3d
from data.options_loader import iv_matrix_from_chains, put_call_stats


def fake_expiries(ticker):
    return [(date.today() + timedelta(weeks=i)).isoformat() for i in range(1, 9)]


def fake_chain(ticker, expiry):
    i = fake_expiries(ticker).index(expiry)
    strikes = np.arange(60, 141, 2)
    vol = .28 + i * .025 + .0004 * (strikes - 102) ** 2
    calls = pd.DataFrame(dict(strike=strikes, impliedVolatility=vol, volume=10))
    puts = pd.DataFrame(dict(strike=strikes, impliedVolatility=vol + .02, volume=6 + i))
    return calls, puts


def fake_history(tickers, start, end):
    days = pd.bdate_range(start, end, inclusive="left")
    prices = 100 + np.random.default_rng(42).normal(0, 1, len(days))
    prices[-1] = 100
    return {ticker: pd.DataFrame({"Close": prices}, index=days) for ticker in tickers}


def test_observed_atm_and_display_interpolation():
    calls = pd.DataFrame(dict(strike=[90, 104], impliedVolatility=[.4, .3]))
    puts = pd.DataFrame(dict(strike=[104], impliedVolatility=[.4]))
    other = pd.DataFrame(dict(strike=[90, 100, 104], impliedVolatility=[.3, .2, .25]))
    matrix = iv_matrix_from_chains({7: (calls, puts), 14: (other, pd.DataFrame())}, 100)
    surface = iv_surface_3d(matrix, selected=7)
    assert surface.data[0].z[0, 1] == pytest.approx(.4 - .05 * 10 / 14)
    assert np.isnan(matrix.loc[100, 7])
    assert atm_quote(matrix, 7, 100) == pytest.approx((104, .35))
    assert list(iv_smile(matrix, 7, spot=100).data[-1].x) == [104]
    assert np.isnan(atm_quote(matrix, 28, 100)[1])


def test_put_call_basis():
    calls = pd.DataFrame(dict(volume=[10], openInterest=[50]))
    puts = pd.DataFrame(dict(volume=[0], openInterest=[20]))
    assert put_call_stats(calls, puts) == (0, "Volume")
    puts["volume"] = np.nan
    assert put_call_stats(calls, puts) == (.4, "Open interest")
    assert np.isnan(put_call_stats(calls, pd.DataFrame())[0])


@pytest.fixture
def app(monkeypatch):
    monkeypatch.setattr(data, "fetch_all_expiries", fake_expiries)
    monkeypatch.setattr(data, "fetch_options_chain", fake_chain)
    monkeypatch.setattr(data, "fetch_ohlcv", fake_history)
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=25)
    app.session_state["option_view"] = "Both"
    return app.switch_page("pages/3_derivatives.py")


def test_expiry_selection(app):
    dates = fake_expiries("NVDA")
    app.run()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 4
    original = app.metric[1].value
    app.button(key=f"choose_{dates[1]}").click().run()
    assert not app.exception
    assert app.selectbox(key="option_expiry").value == dates[1]
    assert app.metric[1].value != original
    app.selectbox(key="option_expiry").select(dates[-1]).run()
    assert not app.exception
    assert app.button(key=f"choose_{dates[-1]}").type == "button"
    assert app.metric[-1].value == "1.30"


def test_single_expiry_and_missing_quotes(app, monkeypatch):
    monkeypatch.setattr(data, "fetch_all_expiries", lambda ticker: fake_expiries(ticker)[:1])
    app.run()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 3
    monkeypatch.setattr(data, "fetch_options_chain", lambda *args: (pd.DataFrame(), pd.DataFrame()))
    app.run()
    assert not app.exception
    assert len(app.get("plotly_chart")) == 1
    assert app.metric[1].value == "—"
