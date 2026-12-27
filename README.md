# AI Impact on Markets Dashboard

## Overview

The AI Impact on Markets Dashboard is a multi-page interactive Streamlit application that tracks how major artificial intelligence milestones—model releases, earnings announcements, partnerships, and regulatory actions—affect equity prices, volatility, sector correlations, options markets, and news sentiment. It brings together market data, macroeconomic context, econometric event studies, and derivatives analytics in Strata, a Streamlit workspace with shared basket and date filters.

The dashboard is designed for quantitative analysts, retail and institutional investors, finance students, and technology researchers who want to evaluate the market footprint of AI stocks without building custom data pipelines from scratch. Users can move seamlessly from high-level price charts to statistical abnormal-return studies, implied volatility surfaces, rolling beta regimes, headline sentiment analysis, and interactive portfolio backtesting.

## Features

- **Market Overview** (`pages/1_overview.py`): Opens with a return comparison against SPY. Select a ticker to compare it with SPY or open an illustrated announcement to start an event study. Price, volume, fundamentals and VIX regimes appear below the comparison.
- **Events** (`pages/events.py`) shows the full announcement timeline for the chosen dates. Use **View all events** from the overview or **Discover → Events**. Search by name, combine categories or jump to a year. Select a row to study that event and choose **Back to events** to return to the filtered list.
- **Event Study** (`pages/2_event_study.py`): Computes market-model Cumulative Abnormal Returns (CAR) and average CAR (CAAR) with 95% confidence bands around selected AI events alongside realized volatility context.
- **Derivatives Surface** (`pages/3_derivatives.py`): Visualizes 3D implied volatility surfaces, front-month volatility smiles, volatility spreads (IV minus 21-day realized volatility), and put-call ratios by expiry.
- **Sector Heatmap** (`pages/4_sector_heatmap.py`): Presents return correlation matrices, cross-period sector return heatmaps, top/bottom performers, rolling beta charts against SPY/QQQ, and event-driven beta shifts.
- **Sentiment Overlay** (`pages/5_sentiment.py`): Overlays daily VADER news sentiment against stock prices with NLP-detected event markers, lag-correlation analysis across `-5` to `+5` days, and a scored headline browser.
- **Portfolio Simulator** (`pages/6_simulator.py`): Backtests custom-weighted AI baskets with daily, weekly, monthly, or buy-and-hold rebalancing, SPY benchmarking, drawdown curves, monthly return heatmaps, and seven risk-adjusted metrics.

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
│   ├── overview.py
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

**Overview returns.** Each selected stock starts with equal weight on the first common trading day. The chart tracks the average cumulative return from adjusted closing prices without rebalancing. SPY uses the same dates when available. The page shows the actual comparison period and identifies excluded tickers.

**Market model event study:** For each ticker and AI event date, daily log returns are regressed against the market benchmark (SPY) over a trailing estimation window (`-120` to `-20` trading days by default) using ordinary least squares (OLS) to obtain intercept (alpha) and slope (beta) estimates. Abnormal returns (AR) inside the selected event window (5 to 20 trading days on either side) are computed as actual returns minus predicted market-model returns, then summed cumulatively to yield Cumulative Abnormal Returns (CAR). Across multiple events or tickers, cross-sectional average CAR (CAAR) is plotted with 95% confidence intervals derived from the cross-sectional standard error.

**Implied volatility surface:** Option chains are fetched across multiple upcoming expiries and pivoted into a strike-by-expiry implied volatility matrix. When rendering the 3D surface, expiry column labels are supported as either integer days-to-expiry or calendar date strings (converted to DTE relative to the current date), and NaN-safe averages draw a horizontal reference plane at the mean implied volatility. Front-month implied volatility is compared against annualized 21-day realized log-return volatility to estimate the volatility spread and highlight potential options over- or under-pricing.

**VADER sentiment:** News headlines and descriptions are scored with VADER (`SentimentIntensityAnalyzer`), producing positive, negative, neutral, and compound polarity scores in `[-1, 1]`. Scores are aggregated to daily mean sentiment and compared against daily stock log returns using Pearson correlation across integer lags from `-5` to `+5` days (where positive lag means sentiment leads price). High-magnitude sentiment days coinciding with AI keywords in article titles are flagged as NLP-detected event dates and optionally overlaid on the dual-axis price-and-sentiment chart.

## Data sources

| Source | Data | Cost | Rate limit |
| --- | --- | --- | --- |
| Yahoo Finance (`yfinance`) | Equity OHLCV, ticker metadata, SPY/QQQ benchmarks, options chains & implied volatility | Free | Unofficial; throttled on burst requests (mitigated with caching) |
| FRED (`fredapi`) | VIX (`VIXCLS`), Federal Funds Rate (`FEDFUNDS`), CPI (`CPIAUCSL`), 10Y Treasury (`DGS10`) | Free (API key required) | Generous free-tier API quota |
| NewsAPI (`newsapi-python`) | English news headlines and descriptions matching AI queries | Free tier available (API key required) | 100 requests/day on free developer plan; ~30-day lookback |

## Requirements

See requirements.txt
