# tests/test_integration.py
"""Integration smoke test. Run with: python -m pytest tests/ -v --tb=short"""
import pytest
import pandas as pd
import numpy as np


# ── DATA LAYER ───────────────────────────────────────────────────────────────
def test_stock_loader():
    from data import fetch_ohlcv, get_ai_basket, get_benchmark
    tickers = get_ai_basket('AI Pure-Play')[:2]
    prices = fetch_ohlcv(tickers, '2024-01-01', '2024-03-01')
    assert len(prices) == 2
    assert all(len(df) > 10 for df in prices.values())


def test_options_loader():
    from data import fetch_all_expiries, build_iv_matrix
    expiries = fetch_all_expiries('NVDA')
    assert len(expiries) > 0
    iv = build_iv_matrix('NVDA', max_expiries=2)
    assert iv.shape[0] > 3


def test_macro_loader():
    from data import fetch_vix
    vix = fetch_vix('2024-01-01', '2024-06-01')
    assert 'VIX' in vix.columns and len(vix) > 50


# ── FEATURE LAYER ────────────────────────────────────────────────────────────
def test_returns_pipeline():
    from data import fetch_ohlcv, get_benchmark
    from features import log_returns, estimate_market_model, compute_abnormal_returns, compute_car
    prices = fetch_ohlcv(['NVDA'], '2022-01-01', '2024-01-01')
    bm = get_benchmark('2022-01-01', '2024-01-01')
    sr = log_returns(prices['NVDA'])['Close']
    mr = pd.Series(np.log(bm['SPY_Close'] / bm['SPY_Close'].shift(1))).dropna()
    alpha, beta, r2 = estimate_market_model(sr, mr)
    ar = compute_abnormal_returns(sr, mr, alpha, beta)
    car = compute_car(ar, '2023-03-14')   # GPT-4 event
    assert len(car) == 21
    assert not car.isna().all()


def test_volatility_pipeline():
    from features import realized_vol, vol_regime
    from data import fetch_ohlcv
    from features import log_returns
    prices = fetch_ohlcv(['NVDA'], '2023-01-01', '2024-01-01')
    ret = log_returns(prices['NVDA'])['Close'].to_frame(name='NVDA')
    rv = realized_vol(ret)
    assert rv['NVDA_RVol'].dropna().mean() > 0


# ── COMPONENT LAYER ──────────────────────────────────────────────────────────
def test_candlestick_component():
    from data import fetch_ohlcv, get_ai_events
    from components.candlestick import annotated_candlestick
    prices = fetch_ohlcv(['NVDA'], '2023-01-01', '2024-01-01')['NVDA']
    fig = annotated_candlestick(prices, get_ai_events(), 'NVDA')
    assert len(fig.data) >= 1


def test_iv_surface_component():
    from data import build_iv_matrix
    from features.volatility import build_vol_surface
    from components.iv_surface import iv_surface_3d
    iv = build_iv_matrix('NVDA', max_expiries=3)
    surf = build_vol_surface(iv)
    fig = iv_surface_3d(surf, 'NVDA')
    assert len(fig.data) >= 1
