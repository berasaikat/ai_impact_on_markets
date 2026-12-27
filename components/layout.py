"""Strata page chrome and illustrated, keyboard-accessible event controls."""
from base64 import b64encode
from datetime import date
from html import escape
from pathlib import Path

import streamlit as st

from components.theme import EVENT_COLORS
from features.overview import event_id, featured_events, suggested_event

ASSETS = Path(__file__).resolve().parents[1] / "assets"


def apply_styles():
    st.html(ASSETS / "strata.css")


def sidebar_brand():
    st.html('<div class="strata-brand">Strata</div><div class="strata-sub">AI Market Impact</div>')


def page_header(title):
    st.html(f'<h1 class="strata-page">{escape(title)}</h1>')


def open_study(event, tickers, *, from_timeline=False):
    st.session_state.study_from_timeline = from_timeline
    st.session_state.study_ids = [event_id(event)]
    st.session_state.study_events = [event["label"]]
    st.session_state.study_tickers = list(tickers)
    st.switch_page("pages/2_event_study.py")


def illustration_uri(category):
    art = ASSETS / "illustrations" / f"{category}.svg"
    return "data:image/svg+xml;base64," + b64encode(art.read_bytes()).decode("ascii")


def view_all_events():
    if st.button("View all events", key="view_events", type="tertiary",
                 icon=":material/north_east:", icon_position="right"):
        st.session_state.pop("timeline_filters", None)
        st.switch_page("pages/events.py")


def event_cover(event, number, tickers):
    category = event["category"]
    key = f"cover_{number}"
    if category in EVENT_COLORS:
        st.html(f"""<style>
            .st-key-{key} button {{
                background-color: {EVENT_COLORS[category]};
                background-image: url("{illustration_uri(category)}");
            }}
        </style>""")
    when = date.fromisoformat(event["date"]).strftime("%d %b %Y")
    label = event["label"].replace("$", r"\$")
    if st.button(f"{label}  \n*{when}*", key=key, width="stretch"):
        open_study(event, tickers)


def summary(headline, detail, events, tickers):
    picks = featured_events(events)
    with st.container(key="review"):
        if picks:
            copy, covers = st.columns([2, 3], gap="medium")
        else:
            copy = st.container()
        with copy:
            st.html(
                '<div class="strata-kicker">Period in review</div>'
                f'<h2 class="strata-headline">{escape(headline)}</h2>'
                f'<div class="strata-detail">{escape(detail)}</div>'
            )
            if not picks:
                st.caption("No events in this range. Widen the date range to see announcements.")
            with st.container(horizontal=True, vertical_alignment="center"):
                if picks:
                    target = suggested_event(picks, st.session_state.get("study_days", 5))
                    if st.button("Open event study", type="primary", help=target["label"]):
                        open_study(target, tickers)
                view_all_events()
        if picks:
            with covers, st.container(key="covers"):
                for n, (column, event) in enumerate(zip(st.columns(len(picks)), picks), 1):
                    with column:
                        event_cover(event, n, tickers)
