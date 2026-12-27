"""Session alignment, market-model estimation, BMP inference and placebo windows."""
from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.stats import t as student_t

from config import ESTIMATION_WINDOW, MIN_ESTIMATION_DAYS
from data.event_catalogue import AI_EVENTS


def event_position(index, event):
    """First benchmark session after the close, or on/after a daytime announcement."""
    if isinstance(event, dict):
        day = pd.Timestamp(event["date"])
        after_close = event.get("after_close", event.get("category") == "earnings")
    else:
        day, after_close = pd.Timestamp(event), False
    pos = index.searchsorted(day, side="right" if after_close else "left")
    if pos == len(index) or index[pos] - day > pd.Timedelta(days=4):
        raise ValueError(f"No nearby market session for {day.date()}")
    return int(pos)


@dataclass
class StudyResult:
    paths: pd.DataFrame
    standard_errors: pd.Series
    sessions: dict
    estimation: dict
    conflicts: dict
    removed: dict


def bmp_test(cars, standard_errors):
    """Two-sided Boehmer–Musumeci–Poulsen standardized cross-sectional t test."""
    se = standard_errors.reindex(cars.index)
    standardized = (cars / se.where(se > 0)).replace([np.inf, -np.inf], np.nan).dropna()
    n = len(standardized)
    if n < 2 or n != len(cars) or np.isclose(standardized.std(ddof=1), 0, atol=1e-12):
        return np.nan, np.nan
    statistic = standardized.mean() / standardized.sem()
    return float(statistic), float(2 * student_t.sf(abs(statistic), n - 1))


class StudyCalendar:
    """Fit observed and placebo windows on exactly the same market calendar."""

    def __init__(self, returns, market, catalogue=AI_EVENTS):
        self.market = market.dropna().sort_index()
        self.index = self.market.index
        self.x = self.market.to_numpy(dtype=float)
        self.stocks = pd.DataFrame(returns, index=self.index)
        self.y = self.stocks.to_numpy(dtype=float)
        self.events = {}
        self.blocked = np.zeros(len(self.index), dtype=bool)
        for event in catalogue:
            try:
                pos = event_position(self.index, event)
            except ValueError:
                continue
            self.events[event["date"], event["label"]] = pos
            # Exclude the reaction and one session on either side, including
            # the close preceding an after-hours earnings release.
            self.blocked[max(0, pos-1):pos+2] = True

    def estimation_rows(self, pos):
        start, stop = ESTIMATION_WINDOW
        rows = np.arange(pos + start, pos + stop)
        return rows[~self.blocked[rows]]

    def fit(self, pos, window, columns):
        """OLS with intercept, using stock-specific complete estimation observations."""
        rows = self.estimation_rows(pos)
        event_slice = slice(pos + window[0], pos + window[1] + 1)
        x, future = self.x[rows], self.x[event_slice]
        y, actual = self.y[rows][:, columns], self.y[event_slice][:, columns]
        valid = np.isfinite(y)
        n = valid.sum(axis=0)
        # Different IPOs and missing prices give different estimation calendars.
        with np.errstate(divide="ignore", invalid="ignore"):
            xbar = (valid * x[:, None]).sum(axis=0) / n
            ybar = np.where(valid, y, 0).sum(axis=0) / n
            dx = x[:, None] - xbar
            sxx = np.where(valid, dx**2, 0).sum(axis=0)
            beta = np.where(valid, dx * (y - ybar), 0).sum(axis=0) / sxx
            residual = np.where(valid, y - ybar - beta * dx, 0)
            variance = (residual**2).sum(axis=0) / (n - 2)
            ar = actual - ybar - (future[:, None] - xbar) * beta
            length = len(future)
            # Variance of the cumulative forecast error, including the
            # covariance from estimating one intercept and slope for all days.
            scale = length + length**2 / n + (future.sum() - length * xbar)**2 / sxx
            se = np.sqrt(variance * scale)
        usable = (n >= MIN_ESTIMATION_DAYS) & (sxx > 0) & np.isfinite(ar).all(axis=0)
        return ar.cumsum(axis=0), np.where(se > 1e-12, se, np.nan), usable

    def study(self, events, window):
        paths, errors, sessions, estimation, conflicts, removed = {}, {}, {}, {}, {}, {}
        for event in events:
            key = event["date"], event["label"]
            try:
                pos = event_position(self.index, event)
            except ValueError:
                continue
            if pos + min(window[0], ESTIMATION_WINDOW[0]) < 0 or pos + window[1] >= len(self.index):
                continue
            sessions[key] = pos
            estimation[key] = self.estimation_rows(pos)
            conflicts[key] = [other for other, p in self.events.items() if other != key
                              and abs(p - pos) <= window[1] - window[0]]
            a, b = ESTIMATION_WINDOW
            removed[key] = [other for other, p in self.events.items() if pos+a-1 <= p < pos+b+1]
            cars, se, usable = self.fit(pos, window, slice(None))
            for j in np.flatnonzero(usable):
                pair = (*key, self.stocks.columns[j])
                paths[pair] = cars[:, j]
                errors[pair] = se[j]
        matrix = pd.DataFrame(paths, index=pd.RangeIndex(window[0], window[1]+1, name="day_offset"))
        if paths:
            matrix.columns.names = ["date", "event", "ticker"]
        return StudyResult(matrix, pd.Series(errors, dtype=float), sessions, estimation, conflicts, removed)

    def placebos(self, pos, window, tickers, count=200, seed=42):
        """Sample distinct pre-event centres with no known reactions inside the window."""
        columns = self.stocks.columns.get_indexer(tickers)
        if not len(columns) or (columns < 0).any():
            raise ValueError("Placebos must use the observed stocks")
        # Limit every event to the same trailing three trading years. Leave
        # enough room for estimation and keep the observed window untouched.
        lo = max(-ESTIMATION_WINDOW[0], pos - 3 * 252)
        hi = pos + window[0] - window[1]
        candidates = np.arange(lo, hi)
        draws = {}
        for center in np.random.default_rng(seed).permutation(candidates):
            if self.blocked[center + window[0]:center + window[1] + 1].any():
                continue
            car, _, valid = self.fit(center, window, columns)
            if valid.all():
                draws[self.index[center]] = car[-1].mean()
                if len(draws) == count:
                    break
        return pd.Series(draws, dtype=float, name="CAAR").sort_index()


def placebo_pvalue(observed, draws):
    """Two-sided random-date tail proportion with the observed result included."""
    if draws.empty or not np.isfinite(observed):
        return np.nan
    return (1 + (draws.abs() >= abs(observed)).sum()) / (1 + len(draws))
