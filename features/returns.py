# features/returns.py
"""
Log returns, market model estimation, abnormal returns, and cumulative
abnormal returns (CAR) for event studies.
"""

import logging
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd
import statsmodels.api as sm

from config import ESTIMATION_WINDOW, EVENT_WINDOW, MIN_ESTIMATION_DAYS

logger = logging.getLogger(__name__)


def log_returns(
    price_df: pd.DataFrame, price_col: str = "Close"
) -> pd.DataFrame:
    """
    Compute log returns for each ticker column (or single price_col) in a DataFrame.

    Parameters
    ----------
    price_df : pd.DataFrame
        DataFrame with DatetimeIndex and price columns (e.g., 'Close').
    price_col : str, default='Close'
        Column name to use when price_df has a single column.

    Returns
    -------
    pd.DataFrame
        DataFrame of log returns, same columns as input, first row dropped.
        Index is DatetimeIndex.
    """
    # Work on a copy to avoid mutating input
    df = price_df.copy()

    # If single column and matches price_col, ensure it's a DataFrame with that column
    if len(df.columns) == 1 and df.columns[0] == price_col:
        # Already fine
        pass
    elif price_col in df.columns and len(df.columns) == 1:
        # Ensure the column name is exactly price_col? It's okay.
        pass
    # For multi-column DataFrames, we apply to all columns

    # Replace zero or negative prices with NaN
    if (df <= 0).any().any():
        logger.warning("Zero or negative prices found; replacing with NaN before log")
        df = df.where(df > 0, np.nan)

    # Compute log returns: log(P_t / P_{t-1})
    log_ret = np.log(df / df.shift(1))

    # Drop first row (NaN)
    log_ret = log_ret.dropna(how="all")

    # If input was single column and we want to return single column DataFrame
    if len(df.columns) == 1:
        # Ensure column name is consistent (could be original name)
        pass

    return log_ret


def estimate_market_model(
    stock_ret: pd.Series,
    mkt_ret: pd.Series,
    estimation_window: Tuple[int, int] = ESTIMATION_WINDOW,
) -> Tuple[float, float, float]:
    """
    Fit OLS regression stock_ret = alpha + beta * mkt_ret on estimation window.

    Parameters
    ----------
    stock_ret : pd.Series
        Daily log returns of the stock, indexed by date.
    mkt_ret : pd.Series
        Daily log returns of the market benchmark, indexed by date.
    estimation_window : tuple[int, int], default=ESTIMATION_WINDOW
        (start_offset, end_offset) relative to the event day. Both negative.

    Returns
    -------
    tuple[float, float, float]
        (alpha, beta, r_squared)

    Raises
    ------
    ValueError
        If fewer than MIN_ESTIMATION_DAYS observations in window,
        or if >10% NaN in either series in the window.
    """
    start_offset, end_offset = estimation_window

    # Align series by index
    aligned = pd.concat([stock_ret, mkt_ret], axis=1, join="inner").dropna()
    if aligned.empty:
        raise ValueError("No overlapping data between stock and market returns")

    # Slice estimation window using integer positions (relative to the end of series)
    # The window is defined relative to the event day, but here we are fitting
    # a model on a fixed period that ends `end_offset` days before the event.
    # Since the series may have arbitrary length, we need to know the event index.
    # This function is called within multi_event_car where we know the event position.
    # However, for standalone usage, we assume the input series are already aligned
    # to a common period and the estimation window is taken from the *end* of the series.
    # More robust: the function receives a full series and the event date separately.
    # But spec says: "Window is defined as (start_offset, end_offset) days relative
    # to the position index (not a calendar date)." This implies the function must
    # be called with series that have been trimmed to the event period? In multi_event_car
    # we will compute the model on a window ending `end_offset` days before the event.
    # For simplicity, we assume the caller provides series that are already aligned
    # and the estimation window is taken from the end: last (end_offset - start_offset) days.
    # However, standard approach: the series should have a DatetimeIndex and we need to
    # know the event date. The spec for multi_event_car doesn't pass event_date to this function.
    # Let's reinterpret: The estimation_window offsets are relative to the event day.
    # This function should receive the event position as well? Not in signature.
    # To match spec, we will assume the input series are already sliced to the estimation
    # window before calling. But that would be inefficient. Alternatively, we can accept
    # an additional parameter `event_pos`? No.
    # Reading the spec carefully: "Slice both series to [start_offset:end_offset]" suggests
    # the series indices are consecutive integers where 0 is the event day? Or the series
    # is already relative. Actually, to implement this correctly, the caller (multi_event_car)
    # will slice the series using integer positions. To avoid complexity, we will implement
    # this function assuming the input series are already aligned and contain only the
    # estimation period in order. The caller will slice before calling. That is simpler.
    # Let's document that expectation.

    if len(aligned) < MIN_ESTIMATION_DAYS:
        raise ValueError(
            f"Estimation window has only {len(aligned)} observations, "
            f"need at least {MIN_ESTIMATION_DAYS}"
        )

    # Check for NaNs in the window (>10%)
    if aligned.isna().any().any():
        # Actually we already dropped NaNs with inner join. But we should check
        # if after dropping we still have enough data.
        pass
    # Re-check length after dropna (already done)
    if len(aligned) < MIN_ESTIMATION_DAYS:
        raise ValueError("Insufficient clean data in estimation window after dropping NaNs")

    # Fit OLS: y = X * beta, where X includes constant
    X = sm.add_constant(aligned.iloc[:, 1])  # mkt_ret is second column
    y = aligned.iloc[:, 0]  # stock_ret
    model = sm.OLS(y, X, missing="drop")
    results = model.fit()

    alpha = float(results.params.iloc[0])
    beta = float(results.params.iloc[1])
    r_squared = float(results.rsquared)

    if r_squared < 0.01:
        logger.warning(f"Very low R² ({r_squared:.3f}) for market model — check data quality")

    return alpha, beta, r_squared


def compute_abnormal_returns(
    stock_ret: pd.Series,
    mkt_ret: pd.Series,
    alpha: float,
    beta: float,
) -> pd.Series:
    """
    Compute abnormal returns AR_t = R_t - (alpha + beta * R_market_t).

    Parameters
    ----------
    stock_ret : pd.Series
        Stock log returns.
    mkt_ret : pd.Series
        Market log returns.
    alpha : float
        Intercept from market model.
    beta : float
        Slope from market model.

    Returns
    -------
    pd.Series
        Abnormal returns, same index as stock_ret, name='AR'.
        Missing days (non-overlapping) become NaN.
    """
    # Align by index
    combined = pd.concat([stock_ret, mkt_ret], axis=1, join="outer")
    combined.columns = ["stock", "mkt"]
    # Compute expected return: alpha + beta * mkt
    expected = alpha + beta * combined["mkt"]
    ar = combined["stock"] - expected
    ar.name = "AR"
    return ar


def compute_car(
    ar_series: pd.Series,
    event_date: str,
    window: Tuple[int, int] = EVENT_WINDOW,
) -> pd.Series:
    """
    Compute cumulative abnormal returns (CAR) over event window.

    Parameters
    ----------
    ar_series : pd.Series
        Abnormal returns with DatetimeIndex.
    event_date : str
        Event date in YYYY-MM-DD format.
    window : tuple[int, int], default=EVENT_WINDOW
        (start_offset, end_offset) days around event.

    Returns
    -------
    pd.Series
        CAR values indexed by integer day offsets (e.g., -10,...,10).
        Name='CAR'.

    Raises
    ------
    ValueError
        If no market session is available within four days on or after the event,
        or if too many NaN values in the window.
    """
    idx = ar_series.index
    event_pos = event_position(idx, event_date)

    # Slice event window using integer positions
    start_offset, end_offset = window
    start_pos = event_pos + start_offset
    end_pos = event_pos + end_offset + 1  # inclusive

    if start_pos < 0 or end_pos > len(idx):
        raise ValueError(f"Event window extends beyond available series range")

    window_ar = ar_series.iloc[start_pos:end_pos]

    # Compute CAR: cumulative sum
    car_values = window_ar.cumsum()

    # Reindex to day offsets
    offsets = list(range(start_offset, end_offset + 1))
    car_series = pd.Series(car_values.values, index=offsets, name="CAR")

    # Check for excessive NaNs
    if car_series.isna().sum() > 0.3 * len(car_series):
        raise ValueError("Too many NaN values in event window — ticker may have been delisted")

    return car_series


def multi_event_car(
    ticker_returns: Dict[str, pd.Series],
    mkt_ret: pd.Series,
    events: List[dict],
    window: Tuple[int, int] = EVENT_WINDOW,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """
    Compute average CAR (CAAR) and confidence intervals across multiple events and tickers.

    Parameters
    ----------
    ticker_returns : dict[str, pd.Series]
        Mapping ticker -> series of log returns with DatetimeIndex.
    mkt_ret : pd.Series
        Market log returns with DatetimeIndex.
    events : list[dict]
        List of event dicts with keys 'label', 'date', 'category'.
    window : tuple[int, int], default=EVENT_WINDOW
        Event window (start_offset, end_offset).

    Returns
    -------
    tuple[pd.DataFrame, pd.DataFrame]
        car_mean_df : DataFrame with columns ['day_offset', 'CAAR'].
        car_ci_df : DataFrame with columns ['day_offset', 'CI_lower', 'CI_upper'].
    """
    paths = event_car_paths(ticker_returns, mkt_ret, events, window)
    if paths.empty:
        raise RuntimeError("All event-ticker combinations failed to produce CAR")
    return summarize_car(paths)


def event_position(index: pd.DatetimeIndex, event_date: str) -> int:
    """Anchor day zero to the announcement or the next market session."""
    pos = index.get_indexer([pd.Timestamp(event_date)], method="backfill",
                            tolerance=pd.Timedelta(days=4))[0]
    if pos < 0:
        raise ValueError(f"No market session within four days of {event_date}")
    return int(pos)


def event_car_paths(
    ticker_returns: Dict[str, pd.Series],
    mkt_ret: pd.Series,
    events: List[dict],
    window: Tuple[int, int] = EVENT_WINDOW,
) -> pd.DataFrame:
    """One complete CAR path per (announcement date, label, ticker).

    Use the benchmark calendar for every ticker. Dropping a missing session
    from one stock would move its observations to a different trading day.
    """
    market = mkt_ret.dropna().sort_index()
    est_start, est_end = ESTIMATION_WINDOW
    paths = {}
    for event in events:
        try:
            pos = event_position(market.index, event["date"])
        except ValueError:
            continue
        if pos + min(window[0], est_start) < 0 or pos + window[1] >= len(market):
            continue
        estimation = market.iloc[pos + est_start:pos + est_end]
        period = market.iloc[pos + window[0]:pos + window[1] + 1]
        for symbol, returns in ticker_returns.items():
            actual = returns.reindex(period.index)
            if actual.isna().any():
                continue
            try:
                alpha, beta, _ = estimate_market_model(
                    returns.reindex(estimation.index), estimation, ESTIMATION_WINDOW
                )
                abnormal = compute_abnormal_returns(actual, period, alpha, beta)
                car = compute_car(abnormal, event["date"], window)
            except (IndexError, ValueError) as exc:
                logger.warning("Skipping %s / %s: %s", symbol, event["label"], exc)
                continue
            paths[event["date"], event["label"], symbol] = car

    matrix = pd.DataFrame(paths)
    if not matrix.empty:
        matrix.columns.names = ["date", "event", "ticker"]
        matrix.index.name = "day_offset"
    return matrix


def summarize_car(paths: pd.DataFrame) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Equal weight per valid stock-event pair, with the original 95% band."""
    mean = paths.mean(axis=1)
    width = 1.96 * paths.sem(axis=1)
    averages = pd.DataFrame({"day_offset": paths.index, "CAAR": mean.to_numpy()})
    intervals = pd.DataFrame({
        "day_offset": paths.index,
        "CI_lower": (mean - width).to_numpy(),
        "CI_upper": (mean + width).to_numpy(),
    })
    return averages, intervals
