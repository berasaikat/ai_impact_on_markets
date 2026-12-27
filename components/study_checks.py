"""Event timing, estimation exclusions and inference alongside CAR charts."""
import numpy as np
import plotly.graph_objects as go
import streamlit as st

from components.theme import CHART, PAPER, PINE, RULE, RUST
from config import ESTIMATION_WINDOW
from features.event_study import bmp_test, placebo_pvalue
from utils.formatting import fmt_pct


def calendar_notes(calendar, result, events, days):
    same, overlapping = set(), set()
    for key, others in result.conflicts.items():
        for other in others:
            if calendar.events[other] == result.sessions[key]:
                same.update([key, other])
            else:
                overlapping.add(key)
    if same:
        st.warning("Confounded · Same reaction session for " + ", ".join(label for _, label in sorted(same))
                   + ". Each label is retained. These returns cannot identify the individual effects.")
    if overlapping:
        st.caption(f"Overlapping windows · {len(overlapping)} selected event(s) share trading days with "
                   "other listed events. See calendar checks below.")
    if any(not e.get("verified", False) for e in events):
        st.warning("At least one date lacks primary confirmation. Treat the result as exploratory.")
    if len(events) == 1:
        event = events[0]
        key = event["date"], event["label"]
        pos = result.sessions[key]
        timing = "After close · " if event.get("after_close") else ""
        st.caption(f"{timing}Day 0 · {calendar.index[pos]:%d %b %Y}  /  "
                   f"Window · {calendar.index[pos-days]:%d %b %Y} – {calendar.index[pos+days]:%d %b %Y}")
    with st.expander("Calendar checks and sources"):
        st.caption("Day 0 uses the next SPY session after an after-close release. "
                   "Estimation excludes each listed reaction and one trading day on either side.")
        for event in events:
            key = event["date"], event["label"]
            st.text(f"{key[0]} · {key[1]}")
            if event.get("source"):
                label = "Primary source" if event.get("verified") else "Secondary report"
                st.markdown(f"[{label} ↗]({event['source']})")
            if event.get("related"):
                st.markdown(f"[Related announcement ↗]({event['related']})")
            if event.get("note"):
                st.caption(event["note"])
            if key not in result.sessions:
                st.caption("Incomplete event or estimation window.")
                continue
            pos = result.sessions[key]
            removed = ESTIMATION_WINDOW[1] - ESTIMATION_WINDOW[0] - len(result.estimation[key])
            st.caption(f"Day 0 · {calendar.index[pos]:%d %b %Y} · {removed} estimation sessions excluded")
            for title, others in [("Overlapping windows", result.conflicts[key]),
                                  ("Estimation exclusions", result.removed[key])]:
                if others:
                    st.text(title + " · " + " / ".join(f"{when} {name}" for when, name in sorted(others)))


def robustness(calendar, result, days):
    st.subheader("Significance and placebos")
    st.caption(f"Boehmer–Musumeci–Poulsen test · Two-sided, full window from −{days} to +{days}. "
               "Tests are separate by event. Stocks reacting together can make p-values too small.")
    rows, samples = [], {}
    for key, pos in result.sessions.items():
        mask = [col[:2] == key for col in result.paths.columns]
        cars = result.paths.loc[days, mask]
        if cars.empty:
            continue
        t, p = bmp_test(cars, result.standard_errors)
        label = f"{key[0]} · {key[1]}"
        rows.append({"Announcement": label, "Stocks": len(cars), "CAAR": fmt_pct(cars.mean()),
                     "BMP t": f"{t:+.3f}" if np.isfinite(t) else "—",
                     "p-value": f"{p:.4g}" if np.isfinite(p) else "—"})
        samples[label] = (pos, list(cars.index.get_level_values("ticker")), cars.mean())
    st.dataframe(rows, hide_index=True, width="stretch")
    st.caption("The test standardises each CAR by its forecast error. It requires at least two stocks, "
               "valid error estimates and variation in standardised returns. P-values are unadjusted for multiple tests.")
    label = (st.selectbox("Placebo comparison", list(samples)) if len(samples) > 1 else next(iter(samples)))
    pos, tickers, observed = samples[label]
    draws = calendar.placebos(pos, (-days, days), tickers)
    if draws.empty:
        st.info("No eligible earlier placebo windows with complete returns for these stocks.")
        return
    p = placebo_pvalue(observed, draws)
    st.write(f"**Observed {fmt_pct(observed)}** · Placebo median {fmt_pct(draws.median())} · "
             f"Empirical p = {p:.4f} · {len(draws)} dates")
    fig = go.Figure(go.Histogram(x=draws, nbinsx=25, marker_color=PINE,
                                  hovertemplate="CAAR %{x}<br>Dates %{y}<extra></extra>"))
    bounds = [min(draws.min(), observed) - .01, max(draws.max(), observed) + .01]
    # A paper outline keeps the marker visible over both bars and gaps.
    fig.add_vline(x=observed, line_color=PAPER, line_width=7)
    fig.add_vline(x=observed, line_color=RUST, line_width=3)
    fig.add_annotation(x=observed, xref="x", y=1, yref="paper", yanchor="bottom",
                       xanchor="left" if observed <= np.mean(bounds) else "right",
                       text="<b>Observed</b>", showarrow=False, bgcolor=RUST,
                       font=dict(color=PAPER, size=13), borderpad=5)
    fig.update_layout(**CHART, height=250, bargap=.08, margin=dict(l=0, r=12, t=40, b=0))
    fig.update_xaxes(tickformat=".1%", showgrid=False, zerolinecolor=RULE, range=bounds)
    fig.update_yaxes(title="Dates", gridcolor=RULE)
    st.plotly_chart(fig, theme=None, width="stretch")
    st.caption("Up to 200 random earlier dates with the same stocks, window and refitted market model. "
               "The empirical p-value counts absolute returns at least as large as observed, with a plus-one correction. "
               "Windows can overlap and unlisted news can affect the sample. A common result is weak evidence of an event effect.")
    if len(draws) < 20:
        st.caption("Few eligible dates. The comparison has limited resolution.")
    st.download_button("Download placebo dates", draws.rename_axis("Day 0").to_csv(), "placebos.csv", "text/csv")
