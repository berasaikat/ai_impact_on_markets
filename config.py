"""
config.py - Configuration constants for AI Market Dashboard

Shared settings, ticker lists and environment keys. Event sources live in data/event_catalogue.py.
Import from this module across all other files.
"""

import os

import streamlit as st
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()

# ============================================================================
# TICKER LISTS
# ============================================================================

# Core AI companies (primary focus)
AI_TICKERS = [
    'NVDA',   # NVIDIA
    'MSFT',   # Microsoft
    'GOOGL',  # Google/Alphabet
    'META',   # Meta Platforms
    'AMD',    # AMD
    'AMZN',   # Amazon
    'TSLA',   # Tesla
    'PLTR',   # Palantir
    'SMCI',   # Super Micro Computer
    'ARM',    # Arm Holdings
    'INTC',   # Intel
    'QCOM'    # Qualcomm
]

# Adjacent AI companies (semiconductors, infrastructure)
AI_ADJACENT_TICKERS = [
    'AVGO',   # Broadcom
    'ASML',   # ASML Holding
    'TSM',    # Taiwan Semiconductor
    'AMAT',   # Applied Materials
    'KLAC',   # KLA Corporation
    'LRCX',   # Lam Research
    'MU',     # Micron Technology
    'WDC',    # Western Digital
    'QCOM',   # Qualcomm Inc
]

# Combined universe for sector heatmap
ALL_TICKERS = list(dict.fromkeys(AI_TICKERS + AI_ADJACENT_TICKERS))

# Benchmark tickers
BENCHMARK_TICKER: str = 'SPY'      # S&P 500 ETF (market proxy for OLS regressions)
AI_INDEX_TICKER: str = 'QQQ'       # Nasdaq 100 ETF (AI sector benchmark)

# ============================================================================
# FRED ECONOMIC SERIES
# ============================================================================

FRED_SERIES = {
    'vix': 'VIXCLS',           # CBOE Volatility Index (daily)
    'fed_funds': 'FEDFUNDS',   # Effective Federal Funds Rate (daily)
    'cpi': 'CPIAUCSL',         # Consumer Price Index for All Urban Consumers (monthly)
    'treasury_10y': 'DGS10',   # 10-Year Treasury Constant Maturity Rate (daily)
    'sp500_pe': 'SP500',       # S&P 500 P/E Ratio (monthly, requires separate calc)
}

# ============================================================================
# EVENT STUDY PARAMETERS
# ============================================================================

ESTIMATION_WINDOW: tuple[int, int] = (-120, -20)   # Trading days before event for OLS estimation
EVENT_WINDOW: tuple[int, int] = (-10, 10)           # Trading days around event for CAR computation
MIN_ESTIMATION_DAYS: int = 60

# Confidence level for CAR bands (95% = 1.96, 90% = 1.645)
CAR_CONFIDENCE_LEVEL = 0.95

# ============================================================================
# DATA CACHING
# ============================================================================

CACHE_TTL_SECONDS: int = 3600          # Cache time-to-live in seconds (1 hour)   
MAX_RETRIES: int = 3                   # Max retries for API calls
RETRY_BACKOFF_FACTOR: int = 2          # Exponential backoff multiplier
PRICE_INTERVAL: str = '1d'

# ============================================================================
# Volatility thresholds
# ============================================================================

REALIZED_VOL_WINDOW: int = 21
ROLLING_BETA_WINDOW: int = 63
VIX_LOW_THRESHOLD: float = 15.0
VIX_HIGH_THRESHOLD: float = 25.0

# ============================================================================
# OPTIONAL API KEYS
# ============================================================================

def _api_key(name: str) -> str:
    """Prefer environment or .env values, then top-level Streamlit secrets."""
    value = os.getenv(name)
    if value:
        return value
    try:
        return st.secrets.get(name, "")
    except FileNotFoundError:
        # Streamlit raises this even for .get() when no secrets file exists.
        return ""


NEWS_API_KEY = _api_key("NEWS_API_KEY")
FRED_API_KEY = _api_key("FRED_API_KEY")

# ============================================================================
# SENTIMENT ANALYSIS PARAMETERS
# ============================================================================

SENTIMENT_THRESHOLD = 0.3         # Threshold for detecting significant sentiment events
SENTIMENT_LAG_RANGE = (-5, 5)     # Days to analyze lead-lag correlation

# Keywords for AI event detection in news
AI_KEYWORDS = [
    'artificial intelligence', 'ai', 'machine learning', 'deep learning',
    'llm', 'language model', 'gpt', 'chatgpt', 'bard', 'gemini', 'claude',
    'llama', 'mistral', 'generative ai', 'foundation model', 'neural network',
    'transformer', 'openai', 'anthropic', 'inflection', 'xai'
]

# ============================================================================
# VISUALIZATION SETTINGS
# ============================================================================

# Color schemes
COLOR_CATEGORIES = {
    'model_release': '#2E86AB',   # Blue
    'earnings': '#A23B72',         # Purple
    'partnership': '#F18F01',      # Orange
    'regulatory': '#C73E1D',       # Red
    'hardware': '#9B59B6',         # Violet
}

# Start of the dashboard's "All history" preset.
DEFAULT_START_DATE = '2022-01-01'

# Chart defaults
CHART_HEIGHT = 600
CHART_WIDTH = None  # Auto-width with container

# ============================================================================
# PORTFOLIO SIMULATOR DEFAULTS
# ============================================================================

DEFAULT_INITIAL_CAPITAL = 100000.0  # $100,000
DEFAULT_REBALANCE_FREQUENCY = 'Monthly'  # Options: 'Daily', 'Weekly', 'Monthly', 'Quarterly', 'Annually', 'Never'

# Risk-free rate for Sharpe ratio (current ~4.5% annualized)
RISK_FREE_RATE = 0.045

# ============================================================================
# HELPER FUNCTIONS
# ============================================================================

# def get_tickers_by_category(category: str) -> list:
#     """Return tickers by category."""
#     categories = {
#         'ai_pure': AI_TICKERS,
#         'ai_adjacent': AI_ADJACENT_TICKERS,
#         'all': ALL_TICKERS,
#         'benchmark': [BENCHMARK_TICKER],
#         'ai_index': [AI_INDEX_TICKER]
#     }
#     return categories.get(category, [])


def __getattr__(name):
    """Keep legacy config.AI_EVENTS imports working without loading data during setup."""
    if name == "AI_EVENTS":
        from data.event_catalogue import AI_EVENTS
        return AI_EVENTS
    raise AttributeError(name)
