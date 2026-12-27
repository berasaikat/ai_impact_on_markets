"""Event timing, exclusion rules and an independent matrix check for BMP."""
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from scipy.stats import ttest_1samp
from streamlit.testing.v1 import AppTest

import data
from config import ALL_TICKERS
from data.event_catalogue import AI_EVENTS
from features.event_study import StudyCalendar, bmp_test, event_position, placebo_pvalue


def sample():
    rng = np.random.default_rng(719)
    index = pd.bdate_range("2023-01-02", periods=500)
    market = pd.Series(rng.normal(0, .012, len(index)), index=index)
    stocks = {s: (i + 1) * market + rng.normal(0, .007, len(index))
              for i, s in enumerate(["NVDA", "MSFT", "META"])}
    return stocks, market


def test_catalogue_timing():
    assert "NVDA" not in data.get_ai_basket("AI Adjacent")
    assert all(data.get_ai_basket(name).count("NVDA") == 1 for name in ("AI Pure-Play", "Both"))
    assert len(set(ALL_TICKERS)) == len(ALL_TICKERS)
    assert all(e["source"].startswith("https://") for e in AI_EVENTS)
    assert len({(e["date"], e["label"]) for e in AI_EVENTS}) == len(AI_EVENTS)
    earnings = [e for e in AI_EVENTS if e["category"] == "earnings"]
    assert all(e["after_close"] for e in earnings)
    assert len([e for e in earnings if e["label"].startswith("NVDA")]) == 15
    dates = pd.to_datetime(["2024-05-24", "2024-05-28", "2024-05-29"])
    assert event_position(dates, {"date": "2024-05-24", "category": "earnings"}) == 1
    assert event_position(dates, {"date": "2024-05-24", "category": "model_release"}) == 0
    with pytest.raises(ValueError):
        event_position(dates, {"date": "2024-05-29", "after_close": True})


def test_overlap_includes_unselected_events():
    stocks, market = sample()
    june = [e for e in AI_EVENTS if e["date"] == "2024-06-10"]
    assert len(june) == 2
    result = StudyCalendar(stocks, market).study(june[:1], (-5, 5))
    assert (june[1]["date"], june[1]["label"]) in result.conflicts["2024-06-10", june[0]["label"]]


def test_estimation_exclusions_and_bmp_against_matrix_ols():
    stocks, market = sample()
    prior = {"date": str(market.index[320].date()), "label": "Prior"}
    event = {"date": str(market.index[399].date()), "label": "Release", "after_close": True}
    key = event["date"], event["label"]
    stocks["NVDA"].iloc[319:322] += 10
    stocks["MSFT"].iloc[359] = np.nan
    calendar = StudyCalendar(stocks, market, [prior, event])
    result = calendar.study([event], (-5, 5))
    assert result.sessions[key] == 400
    assert list(result.estimation[key]) == [i for i in range(280, 380) if i not in (319, 320, 321)]
    standardized = []
    for ticker, series in stocks.items():
        valid = series.iloc[result.estimation[key]].dropna()
        x = np.column_stack((np.ones(len(valid)), market.loc[valid.index]))
        z = np.column_stack((np.ones(11), market.iloc[395:406]))
        beta = np.linalg.lstsq(x, valid.values, rcond=None)[0]
        sigma2 = np.sum((valid.values - x @ beta)**2) / (len(valid) - 2)
        variance = sigma2 * (np.eye(len(z)) + z @ np.linalg.inv(x.T @ x) @ z.T)
        residual = series.iloc[395:406].values - z @ beta
        np.testing.assert_allclose(result.paths[(*key, ticker)], residual.cumsum(), atol=1e-12)
        standardized.append(residual.sum() / np.sqrt(variance.sum()))
    test = ttest_1samp(standardized, 0)
    assert bmp_test(result.paths.loc[5], result.standard_errors) == pytest.approx((test.statistic, test.pvalue))
    assert np.isnan(bmp_test(result.paths.loc[5].head(1), result.standard_errors)[1])


def test_placebos_refit_same_stocks_without_events():
    stocks, market = sample()
    events = [{"date": str(market.index[i].date()), "label": str(i)} for i in (210, 400)]
    calendar = StudyCalendar(stocks, market, events)
    draws = calendar.placebos(400, (-5, 5), list(stocks))
    assert len(draws) == 200 and draws.index.is_unique
    pd.testing.assert_series_equal(draws, calendar.placebos(400, (-5, 5), list(stocks)))
    for day in draws.index:
        pos = market.index.get_loc(day)
        assert pos + 5 < 395
        assert not calendar.blocked[pos-5:pos+6].any()
    fake = {"date": str(draws.index[0].date()), "label": "Placebo"}
    assert draws.iloc[0] == pytest.approx(calendar.study([fake], (-5, 5)).paths.loc[5].mean())
    assert placebo_pvalue(.04, pd.Series([-.05, .04, .02])) == .75
    assert calendar.placebos(125, (-5, 5), list(stocks)).empty


def test_study_ui_timing_and_split(monkeypatch):
    stocks, market = sample()
    def prices(tickers, start, end):
        return {t: pd.DataFrame({"Close": np.exp(s.cumsum())}) for t, s in {**stocks, "SPY": market}.items()}
    monkeypatch.setattr(data, "fetch_ohlcv", prices)
    app = AppTest.from_file(str(Path(__file__).parents[1] / "app.py"), default_timeout=25)
    app.session_state["start_date"] = date(2024, 5, 1)
    app.session_state["end_date"] = date(2024, 6, 30)
    app.session_state["study_ids"] = ["2024-05-22 · NVDA Earnings Q1 FY25"]
    app.switch_page("pages/2_event_study.py").run()
    assert not app.exception
    assert any("23 May 2024" in c.value for c in app.caption)
    assert any("BMP t" in frame.value for frame in app.dataframe)
    selector = app.multiselect(key="study_event_input")
    selector.set_value([next(e for e in selector.options if "Apple Intelligence" in e)]).run()
    assert not app.exception
    assert any("NVDA 10-for-1" in w.value for w in app.warning)
