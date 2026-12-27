# Strata · AI Impact on Markets

**[Open the live dashboard ↗](https://strata-ai-markets.streamlit.app/)** · [Features](#features) · [Local setup](#setup) · [Methodology](#methodology-notes)

Strata is a Streamlit dashboard for exploring how stocks move around AI announcements. Compare a basket with SPY, find a model release or earnings report, then open an event study to see how each stock performed relative to its expected return.

[![Strata market overview with featured AI announcements, cumulative returns against SPY and individual stock rankings](assets/screenshots/market-overview.png)](https://strata-ai-markets.streamlit.app/)

## Features

The shared date picker starts at **Past 3 months**. Pick a preset to update the whole dashboard, or choose **Custom dates** and confirm with **Apply**. **Cancel** keeps the previous range. **All history** starts on January 1, 2022. The header shows the latest shared close for the basket, the ticker’s close or the study end date, depending on the page. Price and sector charts offer shorter windows within the loaded data. **Full period** resets the chart. Stock metrics keep their displayed date range when you zoom.

- **Market Overview** (`pages/1_overview.py`): Opens with a return comparison against SPY. Select a ticker to compare it with SPY or open an illustrated announcement to start an event study. Price, volume, fundamentals and VIX regimes appear below the comparison.
- **Events** (`pages/events.py`) shows the full announcement timeline for the chosen dates. Use **View all events** from the overview or **Discover → Events**. Search by name, combine categories or jump to a year. The header counts matches. **Show all dates** keeps those filters, and **Clear filters** keeps the date range. Select a row to study that event and choose **Back to events** to return to the filtered list.
- **Event Study** (`pages/2_event_study.py`) compares a stock's cumulative abnormal return (CAR) with the basket average (CAAR). Open one announcement, select a ticker under **By stock**, and choose **±5 days**, **±10 days** or **Custom**. Use **Back to basket** to clear the comparison. Selecting multiple announcements shows the pooled study and per-event results.
- **Derivatives** (`pages/3_derivatives.py`) lets you explore the implied volatility surface, select an expiry to inspect its smile and option chain, and compare current at-the-money IV with realized volatility. The expiry list shows each smile and its ATM IV side by side.
- **Sector Heatmap** (`pages/4_sector_heatmap.py`) pairs the correlation matrix with ranked returns for the same window. Compare trailing returns across baskets, plot rolling beta against SPY or QQQ and inspect changes around recent events.
- **Sentiment** (`pages/5_sentiment.py`) pairs a price and daily sentiment chart with searchable, scored headlines. Switch between news coverage and the full date range, inspect AI event markers and compare correlations across lags.
- **Portfolio Simulator** (`pages/6_simulator.py`) compares a custom portfolio with SPY in dollars or cumulative returns. Choose daily, weekly or monthly rebalancing or buy and hold. Inspect target weights, drawdown, monthly returns and seven performance and risk metrics.

### From announcement to event study

Choose **View all events** and **Show all dates**, then filter by **Earnings** and open **NVDA Earnings Q2 FY27**. Select **NVDA** under **By stock** to compare its cumulative abnormal return with the basket average. For after-close reports, day 0 is the next trading session.

| Find an announcement | Compare the reaction |
| --- | --- |
| [![Events timeline with search, category filters and announcements grouped by month](assets/screenshots/events.png)](assets/screenshots/events.png) | [![NVIDIA earnings event study with a five-session window on either side of day 0](assets/screenshots/event-study.png)](assets/screenshots/event-study.png) |

## Setup

1. Clone the repository:
   ```bash
   git clone https://github.com/berasaikat/ai_impact_on_markets.git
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
│   ├── screenshots/
│   └── strata.css
├── components/
│   ├── candlestick.py
│   ├── car_chart.py
│   ├── date_range.py
│   ├── heatmap.py
│   ├── layout.py
│   ├── news.py
│   ├── overview.py
│   ├── research.py
│   ├── study.py
│   ├── study_checks.py
│   ├── theme.py
│   └── iv_surface.py
├── data/
│   ├── __init__.py
│   ├── event_catalogue.py
│   ├── macro_loader.py
│   ├── news_loader.py
│   ├── options_loader.py
│   └── stock_loader.py
├── features/
│   ├── __init__.py
│   ├── beta.py
│   ├── event_study.py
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
│   ├── test_derivatives.py
│   ├── test_inference.py
│   ├── test_research.py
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

**Event dates and timing.** The [event catalogue](data/event_catalogue.py) records the announcement or milestone date, source link and timing convention for each entry. Open **Calendar checks and sources** in the study to see the reaction date, overlaps and estimation exclusions. The date filter uses the original calendar date. Day 0 is the first SPY session strictly after an after-close announcement, including the listed earnings releases. Other dates use the first session on or after the event. The lookup allows up to four calendar days. For example, [NVIDIA’s May 22 earnings](https://nvidianews.nvidia.com/news/nvidia-announces-financial-results-for-first-quarter-fiscal-2025) use May 23, 2024. [NVIDIA’s release schedule](https://investor.nvidia.com/news/press-release-details/2026/NVIDIA-Sets-Conference-Call-for-Third-Quarter-Financial-Results/default.aspx) illustrates its after-close reporting time.

**Overlap and evidence.** Checks use the entire catalogue even when a single event is selected. The first split-adjusted NVDA trading day and [Apple Intelligence](https://www.apple.com/newsroom/2024/06/introducing-apple-intelligence-for-iphone-ipad-and-mac/) share June 10, 2024. These are confounded. The chart retains both labels and weights every complete stock–event pair equally, so selecting both repeats the same session. The split announcement itself occurred on May 22. Entries marked as reported dates rely on secondary coverage and stay visible for exploratory analysis. The DeepSeek selloff is an observed market outcome, so using it to select the event day introduces selection bias.

**Overview returns.** Each selected stock starts with equal weight on the first common trading day. The chart tracks the average cumulative return from adjusted closing prices without rebalancing. SPY uses the same dates when available. The page shows the actual comparison period and identifies excluded tickers.

**Market model.** Regress each stock’s daily log return on SPY with an intercept, using sessions −120 through −21 inclusive. Remove every catalogued reaction day and the session on each side from estimation. At least 60 usable paired returns are required. The chart sums actual minus predicted returns across the selected event window (±5 to ±20 sessions). A missing return excludes that stock for that event. The pointwise 95% band uses the mean ±1.96 cross-sectional standard errors. Correlated stocks and overlapping events can make this band too narrow.

**Significance.** The [Boehmer–Musumeci–Poulsen test](https://doi.org/10.1016/0304-405X(91)90032-F) runs separately for each announcement over the full selected window. For each stock the forecast-error variance of the CAR is `s² × [L + L²/n + (sum(x_event) − L × mean(x_est))² / Sxx]`, where L is the event length, n the estimation count, s² the residual sum of squares divided by n−2 and Sxx the centered sum of squares of SPY returns in estimation. Divide CAR by this forecast standard error and test the mean standardized CAR against zero with a two-sided cross-sectional t test (N−1 degrees of freedom). The displayed CAAR is the unstandardized mean. Fewer than two stocks, missing variance estimates or zero dispersion suppress the test. P-values assume independent stocks, do not correct for repeated testing and can overstate evidence in a closely related basket.

**Random-date placebo.** For each selected comparison, sample up to 200 distinct centers without replacement from the previous 756 trading sessions using seed 42. Each window ends before the observed window begins, avoids every catalogued reaction and its adjacent sessions, and must support the same stocks and estimation rules. Refit the model for each date. The two-sided empirical tail proportion is `(1 + count(|placebo CAAR| ≥ |observed CAAR|)) / (1 + draws)`. The downloadable values are decimal log returns. Placebo windows may overlap each other, unlisted events can occur and market regimes change. A large tail proportion weakens evidence that the result is unusual. Neither test establishes causality.

**IV history limitation.** This dashboard’s yfinance options feed supplies the current chain only. It has no archived option snapshots. The spread compares current ATM IV with the latest 21-session realized volatility. The dashed line is a single current reference across the selected realized history. A historical IV series or historical IV-minus-realized spread requires archived chains or a historical IV provider.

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
