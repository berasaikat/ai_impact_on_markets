"""Compare price and daily VADER scores alongside the underlying headlines."""
from datetime import timedelta

import pandas as pd
import streamlit as st

from components.news import headline_rows, lag_chart, overlay
from config import AI_KEYWORDS, NEWS_API_KEY, SENTIMENT_LAG_RANGE, SENTIMENT_THRESHOLD
from data import fetch_headlines, fetch_ohlcv, get_ai_basket
from features.sentiment import daily_sentiment, detect_ai_events_nlp, score_headlines, sentiment_price_corr
from utils.formatting import fmt_ratio


def articles(query, start, end):
    if not NEWS_API_KEY or not query:
        return pd.DataFrame()
    frame = fetch_headlines(query, start.isoformat(), end.isoformat(), page_size=100)
    if frame.index.name == "publishedAt":
        frame = frame.reset_index()
    if frame.empty or "publishedAt" not in frame or "title" not in frame:
        return pd.DataFrame()
    frame = frame.dropna(subset=["title"]).copy()
    frame["publishedAt"] = pd.to_datetime(frame.publishedAt, errors="coerce", utc=True).dt.tz_localize(None).dt.normalize()
    for column in ["source", "url"]:
        frame[column] = frame[column].fillna("").astype(str) if column in frame else ""
    frame = frame.loc[frame.publishedAt.between(pd.Timestamp(start), pd.Timestamp(end))]
    return score_headlines(frame.sort_values("publishedAt", ascending=False))


def browser(scored):
    st.subheader("Headlines")
    order = st.segmented_control("Sort headlines", ["Latest", "Strongest"], default="Latest",
                                 label_visibility="collapsed", key="news_sort")
    search = st.text_input("Filter headlines", placeholder="Filter by source or title",
                           label_visibility="collapsed", key="news_search").strip()
    matches = scored[(scored.title + " " + scored.source).str.contains(search, case=False, regex=False)]
    if order == "Strongest":
        matches = matches.sort_values("vader_compound", key=abs, ascending=False)
    if matches.empty:
        st.caption("No matching headlines. Try another title or source.")
    else:
        with st.container(height=345, border=False):
            st.html(headline_rows(matches))
        st.caption(f"{len(matches)} of {len(scored)} headlines · VADER score from −1 to +1")


state = st.session_state
start, end = state.start_date, state.end_date
symbols = list(dict.fromkeys(get_ai_basket(state.basket)))
if state.get("news_ticker") not in symbols:
    saved = state.get("last_news_ticker", state.get("last_stock"))
    state.news_ticker = saved if saved in symbols else symbols[0]
stock, topic = st.columns([1, 3])
ticker = stock.selectbox("Compare with", symbols, key="news_ticker")
state.last_news_ticker = ticker
query = topic.text_input("News query", value=state.get("last_query", '"artificial intelligence" OR ChatGPT OR LLM'),
                         key="news_query", help="The query selects headlines independently of the stock.").strip()
state.last_query = query
with st.sidebar:
    st.caption("SENTIMENT")
    show_events = st.checkbox("Mark AI events", value=True, key="news_events",
                              help=f"AI keyword in a title and an absolute VADER score of at least {SENTIMENT_THRESHOLD}.")
    lag = st.slider("Lag (matched sessions)", *SENTIMENT_LAG_RANGE, value=0, key="news_lag",
                    help="Positive lags compare sentiment with later returns on dates with news and prices.")

with st.spinner("Loading prices and headlines…"):
    frame = fetch_ohlcv([ticker], start, end + timedelta(days=1)).get(ticker, pd.DataFrame())
    prices = frame.get("Close", pd.Series(dtype=float)).dropna().sort_index()
    if not prices.empty:
        prices.index = pd.to_datetime(prices.index).tz_localize(None).normalize()
        state.scope_note = f"{ticker} close · {prices.index[-1]:%d %b %Y}"
    scored = articles(query, start, end)

daily = daily_sentiment(scored)
events = detect_ai_events_nlp(scored, SENTIMENT_THRESHOLD, AI_KEYWORDS)
if scored.empty:
    if not NEWS_API_KEY:
        st.info("Add NEWS_API_KEY to Streamlit Secrets or a local .env file and restart the app "
                "to load headlines and sentiment scores.")
    elif not query:
        st.info("Enter a news query to compare headlines with the stock.")
    else:
        st.info("No articles returned. Try a different query or more recent dates within your NewsAPI plan.")
    if not prices.empty:
        st.subheader(f"{ticker} closing price")
        st.plotly_chart(overlay(ticker, prices, daily, []), theme=None, width="stretch")
    else:
        st.caption("No closing prices for the selected period.")
    st.stop()

correlations = {}
if len(prices) >= 2 and len(daily.index.intersection(prices.index[1:])) >= 10:
    for offset in range(SENTIMENT_LAG_RANGE[0], SENTIMENT_LAG_RANGE[1] + 1):
        correlations[offset] = sentiment_price_corr(daily, prices, lag=offset)
valid = {k: v for k, v in correlations.items() if pd.notna(v)}
with st.container(key="research_summary"):
    a, b, c, d = st.columns(4)
    a.metric("Headlines", len(scored))
    b.metric("Mean daily score", f"{daily.mean():+.3f}")
    c.metric("AI event days", len(events))
    d.metric(f"Correlation · lag {lag:+d}", fmt_ratio(valid.get(lag), 3))

chart, feed = st.columns([1.85, 1], gap="medium")
with chart:
    st.subheader("Price and sentiment")
    span = st.segmented_control("Chart range", ["News dates", "Full period"], default="News dates",
                                label_visibility="collapsed", key="news_range")
    first, last = daily.index[0], daily.index[-1]
    st.caption(f"News coverage · {first:%d %b %Y} – {last:%d %b %Y} · {len(daily)} days with articles")
    shown = prices if span == "Full period" else prices.loc[first:last]
    if shown.empty:
        st.caption(f"No {ticker} closes in this window. Showing sentiment only.")
    st.plotly_chart(overlay(ticker, shown, daily, events if show_events else []), theme=None, width="stretch")
    st.caption("Bars show the daily mean score of headlines and descriptions. Days without news have no bar.")
with feed, st.container(key="news_browser", gap="small"):
    browser(scored)

st.divider()
st.subheader("Sentiment and return correlation")
if valid:
    highest = max(valid, key=valid.get)
    st.caption(f"Highest correlation · {valid[highest]:+.3f} at lag {highest:+d}. "
               f"Positive lags compare news with later {ticker} log returns. Only sessions with both are counted.")
    st.plotly_chart(lag_chart(correlations, lag), theme=None, width="stretch")
    if lag not in valid:
        st.caption("Insufficient paired observations or variation at this lag.")
else:
    st.info("Correlation needs at least 10 overlapping sessions with variation in both returns and scores.")
