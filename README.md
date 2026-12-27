# AI Impact on Markets Dashboard

## Overview

The AI Impact on Markets Dashboard is a multi-page interactive Streamlit application that tracks how major artificial intelligence milestones—model releases, earnings announcements, partnerships, and regulatory actions—affect equity prices, volatility, sector correlations, options markets, and news sentiment. It brings together market data, macroeconomic context, econometric event studies, and derivatives analytics in Strata, a Streamlit workspace with shared basket and date filters.

The dashboard is designed for quantitative analysts, retail and institutional investors, finance students, and technology researchers who want to evaluate the market footprint of AI stocks without building custom data pipelines from scratch. Users can move seamlessly from high-level price charts to statistical abnormal-return studies, implied volatility surfaces, rolling beta regimes, headline sentiment analysis, and interactive portfolio backtesting.

## Features

- **Market Overview** (`pages/1_overview.py`): Opens with a return comparison against SPY. Select a ticker to compare it with SPY or open an illustrated announcement to start an event study. Price, volume, fundamentals and VIX regimes appear below the comparison.
- **Events** (`pages/events.py`) shows the full announcement timeline for the chosen dates. Use **View all events** from the overview or **Discover → Events**. Search by name, combine categories or jump to a year. Select a row to study that event and choose **Back to events** to return to the filtered list.
- **Event Study** (`pages/2_event_study.py`) compares a stock's cumulative abnormal return (CAR) with the basket average (CAAR). Open one announcement, select a ticker under **By stock**, and choose **±5 days**, **±10 days** or **Custom**. Use **Back to basket** to clear the comparison. Selecting multiple announcements shows the pooled study and per-event results.
- **Derivatives** (`pages/3_derivatives.py`) lets you explore the implied volatility surface, select an expiry to inspect its smile and option chain, and compare current at-the-money IV with realized volatility. The expiry list shows each smile and its ATM IV side by side.
- **Sector Heatmap** (`pages/4_sector_heatmap.py`) pairs the correlation matrix with ranked returns for the same window. Compare trailing returns across baskets, plot rolling beta against SPY or QQQ and inspect changes around recent events.
- **Sentiment** (`pages/5_sentiment.py`) pairs a price and daily sentiment chart with searchable, scored headlines. Switch between news coverage and the full date range, inspect AI event markers and compare correlations across lags.
- **Portfolio Simulator** (`pages/6_simulator.py`) compares a custom portfolio with SPY in dollars or cumulative returns. Choose daily, weekly or monthly rebalancing or buy and hold. Inspect target weights, drawdown, monthly returns and seven performance and risk metrics.

## Setup

1. Clone the repository:
   ```bash
   git clone <repository-url>
   cd ai_impact_on_markets
   ```
2. Create and activate a Python virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows PowerShell: .\venv\Scripts\Activate.ps1
   ```
3. Install project dependencies:
   ```bash
   pip install -r requirements.txt
   ```
4. Copy the environment template to create your local `.env` file:
   ```bash
   cp .env.example .env  # On Windows PowerShell: Copy-Item .env.example .env
   ```
5. Add your optional API keys (`NEWS_API_KEY` and `FRED_API_KEY`) to `.env`.
6. Launch the dashboard:
   ```bash
   streamlit run app.py
   ```

## Free API keys

Both API keys are optional—the dashboard degrades gracefully without them by skipping or annotating features that require external news or FRED macroeconomic feeds.

- **NewsAPI**: Register for a free account at [newsapi.org](https://newsapi.org), copy your API key from the account dashboard, and assign it to `NEWS_API_KEY` in `.env`. Used for fetching headlines on the Sentiment Overlay page (free tier typically covers recent articles only).
- **FRED**: Request a free API key at [fred.stlouisfed.org/docs/api/api_key.html](https://fred.stlouisfed.org/docs/api/api_key.html), and assign it to `FRED_API_KEY` in `.env`. Used for macroeconomic series such as VIX, Federal Funds Rate, and CPI.

## Project structure

```text
ai_impact_on_markets/
├── .streamlit/
│   └── config.toml
├── assets/
│   ├── illustrations/
│   └── strata.css
├── components/
│   ├── candlestick.py
│   ├── car_chart.py
│   ├── heatmap.py
│   ├── layout.py
│   ├── news.py
│   ├── overview.py
│   ├── research.py
│   ├── study.py
│   ├── theme.py
│   └── iv_surface.py
├── data/
│   ├── __init__.py
│   ├── macro_loader.py
│   ├── news_loader.py
│   ├── options_loader.py
│   └── stock_loader.py
├── features/
│   ├── __init__.py
│   ├── beta.py
│   ├── overview.py
│   ├── portfolio.py
│   ├── returns.py
│   ├── sentiment.py
│   └── volatility.py
├── pages/
│   ├── 1_overview.py
│   ├── events.py
│   ├── 2_event_study.py
│   ├── 3_derivatives.py
│   ├── 4_sector_heatmap.py
│   ├── 5_sentiment.py
│   └── 6_simulator.py
├── tests/
│   ├── smoke_test_project_configuration.py
│   ├── test_event_study.py
│   ├── test_overview.py
│   └── test_integration.py
├── utils/
│   ├── cache.py
│   └── formatting.py
├── .env.example
├── .gitignore
├── app.py
├── config.py
├── README.md
└── requirements.txt
```

## Methodology notes

**Event alignment.** Day zero is the first SPY session on or after the announcement, within four calendar days. Each comparison uses the same SPY trading dates for all stocks. A stock with missing returns inside the window is excluded for that event. Each complete stock–event pair has equal weight, including the highlighted stock. The confidence band describes the mean and requires at least two observations.

**Overview returns.** Each selected stock starts with equal weight on the first common trading day. The chart tracks the average cumulative return from adjusted closing prices without rebalancing. SPY uses the same dates when available. The page shows the actual comparison period and identifies excluded tickers.

**Market model event study:** For each ticker and AI event date, daily log returns are regressed against the market benchmark (SPY) over a trailing estimation window (`-120` to `-20` trading days by default) using ordinary least squares (OLS) to obtain intercept (alpha) and slope (beta) estimates. Abnormal returns (AR) inside the selected event window (5 to 20 trading days on either side) are computed as actual returns minus predicted market-model returns, then summed cumulatively to yield Cumulative Abnormal Returns (CAR). Across multiple events or tickers, cross-sectional average CAR (CAAR) is plotted with 95% confidence intervals derived from the cross-sectional standard error.

**Implied volatility surface.** Each strike shows the mean of available call and put IV for that expiry. The surface interpolates between strikes for display. The mean plane and the smile use observed quotes. ATM IV comes from the quoted strike nearest the latest close. The spread subtracts annualized 21-day realized log-return volatility from current ATM IV and is expressed in percentage points. The date filter applies to realized volatility history. The dashed reference line represents a single current ATM quote for the selected expiry. Put–call ratios use contract volume, with open interest as a labeled fallback when volume is unavailable.

**VADER sentiment.** The news query selects articles independently of the comparison stock. VADER scores the headline and description together. The chart shows the daily mean compound score and optionally flags strong scores on articles with AI keywords. Pearson correlations use daily log returns and lags from −5 to +5 matched sessions. Positive lags compare sentiment with later returns. Each lag requires at least 10 pairs.

**Portfolio simulation.** Positive weights are scaled to 100%. The portfolio starts at the first shared adjusted close and uses only dates with prices for every funded holding. SPY uses the same capital and dates when available. Weekly and monthly rebalancing resets holdings before the first return of each new period. Drawdown includes the initial investment and the monthly matrix includes partial months. The model excludes taxes and trading costs.

## Data sources

| Source | Data | Cost | Rate limit |
| --- | --- | --- | --- |
| Yahoo Finance (`yfinance`) | Equity OHLCV, ticker metadata, SPY/QQQ benchmarks, options chains & implied volatility | Free | Unofficial; throttled on burst requests (mitigated with caching) |
| FRED (`fredapi`) | VIX (`VIXCLS`), Federal Funds Rate (`FEDFUNDS`), CPI (`CPIAUCSL`), 10Y Treasury (`DGS10`) | Free (API key required) | Generous free-tier API quota |
| NewsAPI (`newsapi-python`) | English news headlines and descriptions matching AI queries | Free tier available (API key required) | 100 requests/day on free developer plan; ~30-day lookback |

## Requirements

See requirements.txt
