"""Portfolio rebalancing, return and risk calculations."""
import numpy as np
import pandas as pd


def simulate_portfolio_nav(
    ret_matrix: pd.DataFrame,
    weights_series: pd.Series,
    initial_capital: float,
    freq: str,
) -> pd.Series:
    """
    Simulate portfolio NAV from aligned log returns matrix and target weights.

    Supports 'Daily', 'Weekly', 'Monthly', and 'Buy and hold'.
    """
    # Scale relative weights before compounding, including for buy-and-hold.
    weights_series = weights_series.reindex(ret_matrix.columns).fillna(0.0)
    if (weights_series < 0).any() or weights_series.sum() <= 0:
        raise ValueError("Expected non-negative weights with a positive total.")
    w = (weights_series / weights_series.sum()).to_numpy()
    simple_ret = np.expm1(ret_matrix)
    dates = simple_ret.index

    if freq == "Daily":
        port_daily = simple_ret.values @ w
        nav_vals = initial_capital * np.cumprod(1.0 + port_daily)
        return pd.Series(nav_vals, index=dates, name="Portfolio_NAV")

    # Holdings-based simulation for Weekly, Monthly, and Buy-and-Hold
    holdings = initial_capital * w.copy()
    nav_list = []
    prev_period = None

    for i, (dt, row) in enumerate(zip(dates, simple_ret.values)):
        if freq == "Weekly":
            iso = dt.isocalendar()
            cur_period = (iso.year, iso.week)
        elif freq == "Monthly":
            cur_period = (dt.year, dt.month)
        else:
            cur_period = None

        # Rebalance at start of new week/month before applying that day's return
        if i > 0 and cur_period is not None and cur_period != prev_period:
            total_val = holdings.sum()
            holdings = total_val * w

        holdings = holdings * (1.0 + row)
        nav_list.append(holdings.sum())
        prev_period = cur_period

    return pd.Series(nav_list, index=dates, name="Portfolio_NAV")


def compute_metrics(nav: pd.Series, initial_capital: float) -> dict[str, float]:
    """Compute the 7 portfolio performance and risk metrics."""
    if nav.empty or initial_capital <= 0:
        return {
            "total_return": np.nan,
            "annualised_return": np.nan,
            "sharpe": np.nan,
            "sortino": np.nan,
            "max_drawdown": np.nan,
            "calmar": np.nan,
            "volatility": np.nan,
        }

    # Daily returns including day 1 vs initial_capital
    first_ret = (nav.iloc[0] / initial_capital) - 1.0
    daily_ret = nav.pct_change()
    daily_ret.iloc[0] = first_ret
    daily_ret = daily_ret.dropna()

    n_days = len(nav)
    total_return = (nav.iloc[-1] / initial_capital) - 1.0
    annualised_return = (1.0 + total_return) ** (252.0 / n_days) - 1.0

    ret_mean = float(daily_ret.mean())
    ret_std = float(daily_ret.std(ddof=1)) if len(daily_ret) > 1 else np.nan
    volatility = ret_std * np.sqrt(252.0) if pd.notna(ret_std) else np.nan

    sharpe = (
        (ret_mean / ret_std) * np.sqrt(252.0)
        if pd.notna(ret_std) and ret_std > 0
        else np.nan
    )

    downside = daily_ret[daily_ret < 0]
    downside_std = float(downside.std(ddof=1)) if len(downside) > 1 else np.nan
    sortino = (
        (ret_mean / downside_std) * np.sqrt(252.0)
        if pd.notna(downside_std) and downside_std > 0
        else np.nan
    )

    drawdown = (nav / nav.cummax().clip(lower=initial_capital)) - 1.0
    max_drawdown = float(drawdown.min())
    calmar = (
        annualised_return / abs(max_drawdown)
        if max_drawdown != 0 and pd.notna(max_drawdown)
        else np.nan
    )

    return {
        "total_return": float(total_return),
        "annualised_return": float(annualised_return),
        "sharpe": float(sharpe) if pd.notna(sharpe) else np.nan,
        "sortino": float(sortino) if pd.notna(sortino) else np.nan,
        "max_drawdown": float(max_drawdown),
        "calmar": float(calmar) if pd.notna(calmar) else np.nan,
        "volatility": float(volatility) if pd.notna(volatility) else np.nan,
    }


def build_monthly_returns_matrix(nav: pd.Series) -> pd.DataFrame:
    """Compute calendar returns from a path including the initial investment."""
    if nav.empty:
        return pd.DataFrame()
    monthly_nav = nav.resample("ME").last()
    monthly_ret = monthly_nav.pct_change(fill_method=None)
    monthly_ret.iloc[0] = monthly_nav.iloc[0] / nav.iloc[0] - 1
    monthly_ret = monthly_ret.dropna()
    if monthly_ret.empty:
        return pd.DataFrame()

    df = monthly_ret.to_frame(name="ret")
    df["Year"] = df.index.year
    df["Month"] = df.index.month

    month_names = [
        "Jan", "Feb", "Mar", "Apr", "May", "Jun",
        "Jul", "Aug", "Sep", "Oct", "Nov", "Dec",
    ]
    pivot = df.pivot(index="Year", columns="Month", values="ret")
    pivot = pivot.reindex(columns=range(1, 13))
    pivot.columns = month_names
    return pivot
