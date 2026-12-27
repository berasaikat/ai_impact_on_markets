"""Price and sentiment overlay, lag comparison and linked article rows."""
from html import escape

import plotly.graph_objects as go
from plotly.subplots import make_subplots

from components.theme import CHART, INK, PINE, RULE, RUST


def overlay(ticker, prices, sentiment, events):
    fig = make_subplots(specs=[[{"secondary_y": True}]])
    if not sentiment.empty:
        fig.add_bar(x=sentiment.index, y=sentiment, name="Daily sentiment", secondary_y=True,
                    marker_color=[PINE if v >= 0 else RUST for v in sentiment], opacity=.55,
                    hovertemplate="%{y:+.3f}<extra>Sentiment</extra>")
    if not prices.empty:
        fig.add_scatter(x=prices.index, y=prices, name=f"{ticker} close", secondary_y=False,
                        mode="lines+markers" if len(prices) < 30 else "lines",
                        line=dict(color=INK, width=2.2), marker_size=4,
                        hovertemplate="$%{y:,.2f}<extra>" + ticker + "</extra>")
    if events:
        fig.add_scatter(x=events, y=[.94] * len(events), name="AI events", mode="markers",
                        marker=dict(size=8, symbol="diamond", color="#946124"), secondary_y=True,
                        hovertemplate="AI keyword and strong sentiment<extra></extra>")
    fig.update_layout(**CHART, height=345, hovermode="x unified", margin=dict(l=0, r=5, t=12, b=0),
                      legend=dict(orientation="h", yanchor="bottom", y=1.03))
    fig.update_xaxes(showgrid=False)
    fig.update_yaxes(secondary_y=False, gridcolor=RULE, tickprefix="$", visible=not prices.empty)
    fig.update_yaxes(secondary_y=True, range=[-1, 1], showgrid=False, zerolinecolor="#998E79",
                     visible=not sentiment.empty)
    return fig


def lag_chart(correlations, selected):
    fig = go.Figure(go.Bar(
        x=list(correlations), y=list(correlations.values()),
        marker_color=[INK if lag == selected else PINE if r >= 0 else RUST for lag, r in correlations.items()],
        hovertemplate="Lag %{x:+d}<br>Pearson r %{y:+.3f}<extra></extra>",
    ))
    fig.update_layout(**CHART, height=260, margin=dict(l=0, r=10, t=10, b=0))
    fig.update_xaxes(dtick=1, tickformat="+d", showgrid=False)
    fig.update_yaxes(gridcolor=RULE, zerolinecolor=INK, tickformat=".2f")
    return fig


def headline_rows(frame):
    rows = []
    for article in frame.itertuples():
        title = escape(article.title)
        if article.url.startswith(("https://", "http://")):
            title = f'<a href="{escape(article.url)}" rel="noopener noreferrer" target="_blank">{title} ↗</a>'
        score = article.vader_compound
        color = PINE if score > 0 else RUST if score < 0 else INK
        rows.append(f'<article class="news-row"><header><span>{article.publishedAt:%d %b %Y} · '
                    f'{escape(article.source)}</span><span class="strata-value" style="color:{color}">'
                    f'{score:+.3f}</span></header>{title}</article>')
    return "".join(rows)
