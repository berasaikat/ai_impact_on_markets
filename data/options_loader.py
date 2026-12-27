import logging
import numpy as np
import pandas as pd
import yfinance as yf
from typing import List, Tuple

from utils.cache import cached

logger = logging.getLogger(__name__)

@cached(ttl=3600)
def fetch_all_expiries(ticker: str) -> List[str]:
    """Return all available option expiry date strings for a ticker in YYYY-MM-DD format."""
    try:
        tk_obj = yf.Ticker(ticker)
        expiries = list(tk_obj.options)
        return sorted(expiries)
    except Exception as e:
        logger.warning(f"Error fetching expiries for {ticker}: {e}")
        return []

@cached(ttl=1800)
def fetch_options_chain(ticker: str, expiry: str) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Fetch one expiry's options chain. Returns (calls, puts)."""
    try:
        tk_obj = yf.Ticker(ticker)
        chain = tk_obj.option_chain(expiry)
        
        calls = chain.calls.copy()
        puts = chain.puts.copy()
        
        desired_cols = ['strike', 'lastPrice', 'bid', 'ask', 'volume', 'openInterest', 'impliedVolatility', 'inTheMoney']
        
        calls = calls[[c for c in desired_cols if c in calls.columns]]
        puts = puts[[c for c in desired_cols if c in puts.columns]]
        
        calls = calls.reset_index(drop=True)
        puts = puts.reset_index(drop=True)
        
        numeric_cols = ['strike', 'lastPrice', 'bid', 'ask', 'volume', 'openInterest', 'impliedVolatility']
        for col in numeric_cols:
            if col in calls.columns:
                calls[col] = pd.to_numeric(calls[col], errors='coerce').astype('float64')
            if col in puts.columns:
                puts[col] = pd.to_numeric(puts[col], errors='coerce').astype('float64')
                
        # Drop rows where IV == 0 or IV <= 0
        if 'impliedVolatility' in calls.columns:
            calls = calls[calls['impliedVolatility'] > 0]
        if 'impliedVolatility' in puts.columns:
            puts = puts[puts['impliedVolatility'] > 0]
            
        return calls, puts
    except Exception as e:
        logger.warning(f"Error fetching options chain for {ticker} at {expiry}: {e}")
        return pd.DataFrame(), pd.DataFrame()

@cached(ttl=1800)
def build_iv_matrix(ticker: str, max_expiries: int = 8) -> pd.DataFrame:
    """Build a 2D matrix of implied volatility with strikes as index and expiry dates as columns."""
    expiries = fetch_all_expiries(ticker)
    if not expiries:
        return pd.DataFrame()
        
    expiries = expiries[:max_expiries]
    
    try:
        spot_history = yf.Ticker(ticker).history(period='1d')
        if spot_history.empty:
            return pd.DataFrame()
        spot_price = float(spot_history['Close'].iloc[-1])
    except Exception as e:
        logger.warning(f"Error fetching spot price for {ticker}: {e}")
        return pd.DataFrame()

    chains = {exp: fetch_options_chain(ticker, exp) for exp in expiries}
    return iv_matrix_from_chains(chains, spot_price)


def iv_matrix_from_chains(chains, spot_price: float) -> pd.DataFrame:
    """Average call and put IV at each strike using one shared set of chains."""
    iv_data = []
    for exp, (calls, puts) in chains.items():
        
        combined = pd.concat([calls, puts], ignore_index=True)
        if combined.empty or 'strike' not in combined.columns or 'impliedVolatility' not in combined.columns:
            continue
            
        avg_iv = combined.groupby('strike')['impliedVolatility'].mean().reset_index()
        avg_iv['expiry'] = exp
        iv_data.append(avg_iv)
        
    if not iv_data:
        return pd.DataFrame()
        
    all_iv = pd.concat(iv_data, ignore_index=True)
    
    iv_matrix = all_iv.pivot(index='strike', columns='expiry', values='impliedVolatility')
    iv_matrix = iv_matrix.dropna(how='all')
    
    if np.isfinite(spot_price):
        iv_matrix = iv_matrix.loc[iv_matrix.index.to_series().between(spot_price * .4, spot_price * 1.6)]
    
    iv_matrix.index = iv_matrix.index.astype('float64')
    iv_matrix = iv_matrix.sort_index(ascending=True)
    
    return iv_matrix

@cached(ttl=1800)
def get_put_call_ratio(ticker: str, expiry: str) -> float:
    """Compute put-call ratio by volume for a given expiry."""
    ratio, _ = put_call_stats(*fetch_options_chain(ticker, expiry))
    return ratio


def put_call_stats(calls: pd.DataFrame, puts: pd.DataFrame) -> Tuple[float, str]:
    """Return both the ratio and its basis, including the open-interest fallback."""
    for field, label in [("volume", "Volume"), ("openInterest", "Open interest")]:
        if field not in calls or field not in puts:
            continue
        denominator = calls[field].sum(min_count=1)
        numerator = puts[field].sum(min_count=1)
        if pd.isna(denominator) or pd.isna(numerator):
            continue
        if denominator > 0:
            return float(numerator / denominator), label
        if numerator > 0:
            break
    return np.nan, "Unavailable"
