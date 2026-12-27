"""Rebase adjusted closes on a common trading calendar for fair comparisons."""

import pandas as pd


def period_start(end, period):
    """Calendar boundary of a trailing period ending at the last plotted session."""
    if period == "YTD":
        return end.replace(month=1, day=1)
    unit = {"W": "weeks", "M": "months", "Y": "years"}[period[-1]]
    return end - pd.DateOffset(**{unit: int(period[:-1])})


def zoom_periods(index):
    """Keep distinct zooms that shorten the loaded history and retain two sessions."""
    if len(index) < 3:
        return []
    choices = []
    seen = {0}
    for period in ("1W", "1M", "3M", "6M", "YTD", "1Y"):
        start = period_start(index[-1], period)
        first = index.searchsorted(start)
        if first not in seen and first <= len(index) - 2:
            choices.append(period)
            seen.add(first)
    return choices


def period_returns(prices, tickers, benchmark):
    """Return stock paths and an optional benchmark, all starting at zero.

    Equal starting weights with no rebalancing make the basket path the
    arithmetic mean of the individual cumulative returns.
    """
    def close(symbol):
        frame = prices.get(symbol)
        if frame is None or "Close" not in frame:
            return pd.Series(dtype=float)
        series = frame["Close"].dropna().sort_index()
        return series[series.gt(0) & series.lt(float("inf"))]

    stocks = {}
    for symbol in dict.fromkeys(tickers):
        series = close(symbol)
        if len(series) >= 2:
            stocks[symbol] = series
    frame = pd.DataFrame(stocks).dropna()
    if len(frame) < 2:
        return pd.DataFrame(), None
    market = close(benchmark)
    common = frame.index.intersection(market.index)
    if len(common) < 2:
        return frame.div(frame.iloc[0]) - 1, None
    frame, market = frame.loc[common], market.loc[common]
    return frame.div(frame.iloc[0]) - 1, market.div(market.iloc[0]) - 1


def event_id(event):
    """Distinguish recurring announcements and events on the same date."""
    return f"{event['date']} · {event['label']}"


def events_in_range(events, start, end):
    return sorted(
        (e for e in events if start.isoformat() <= e["date"] <= end.isoformat()),
        key=lambda e: e["date"], reverse=True,
    )


def featured_events(events):
    """Prefer recent events from distinct categories, then fill any gaps."""
    latest = {}
    for event in events:
        latest.setdefault(event["category"], event)
    picks = list(latest.values())[:3]
    return (picks + [e for e in events if e not in picks])[:3]


def suggested_event(events, days):
    """Prefer an announcement with time for the requested post-event window."""
    cutoff = (pd.Timestamp.today() - pd.offsets.BDay(days + 1)).date().isoformat()
    return next((e for e in events if e["date"] <= cutoff), events[0])
