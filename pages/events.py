"""Browse the dated AI announcements independently of market data availability."""
from collections import Counter
from datetime import date
from itertools import groupby

import streamlit as st

from components.date_range import init_period, preset_ranges, set_period
from components.layout import apply_styles, illustration_uri, open_study, page_header
from components.theme import EVENT_COLORS
from data import get_ai_basket, get_ai_events
from features.overview import events_in_range

CATEGORIES = {
    "model_release": "Models",
    "earnings": "Earnings",
    "partnership": "Partnerships",
    "regulatory": "Regulation",
    "hardware": "Infrastructure",
    "market": "Markets",
}


def clear_filters():
    st.session_state.event_search = ""
    st.session_state.event_categories = []
    st.session_state.event_year = "All years"


def show_all_dates():
    set_period("All history", preset_ranges(date.today())["All history"])


state = st.session_state
# The first direct /events visit on a cold server can be dispatched by
# Streamlit's pages directory before app.py has built the shared controls.
standalone = "start_date" not in state
if standalone:
    st.set_page_config(layout="wide", page_title="Events · Strata")
    apply_styles()
    page_header("Events")
    standalone_status = st.empty()
    init_period()
    state.basket = "AI Pure-Play"
catalogue = get_ai_events()
date_counts = Counter(e["date"] for e in catalogue)
available = events_in_range(catalogue, state.start_date, state.end_date)
years = ["All years", *sorted({e["date"][:4] for e in available}, reverse=True)]

# Streamlit removes page-local widget keys on navigation. Keep a separate
# snapshot so a return from a study restores the same list.
saved = state.get("timeline_filters", {})
if "event_search" not in state:
    state.event_search = saved.get("query", "")
    state.event_categories = saved.get("categories", [])
    state.event_year = saved.get("year", "All years")
if state.event_year not in years:
    state.event_year = "All years"

with st.container(key="timeline_filters"):
    search, year_picker, reset = st.columns([3, 1.25, 1], vertical_alignment="center")
    query = search.text_input("Search events", key="event_search", icon=":material/search:",
                              placeholder="Search announcements…", label_visibility="collapsed")
    year = year_picker.selectbox("Year", years, key="event_year", label_visibility="collapsed")
    reset.button("Clear filters", type="tertiary", on_click=clear_filters, key="clear_events")
    categories = st.pills("Categories", list(CATEGORIES.values()), selection_mode="multi",
                          key="event_categories", label_visibility="collapsed")
state.timeline_filters = dict(query=query, categories=categories, year=year)

terms = query.casefold().split()
matches = [
    event for event in available
    if (year == "All years" or event["date"].startswith(year))
    and (not categories or CATEGORIES[event["category"]] in categories)
    and all(term in event["label"].casefold() for term in terms)
]
state.scope_note = f"{len(matches)} of {len(available)} announcements"
if standalone:
    standalone_status.caption(state.scope_note)
with st.container(horizontal=True, vertical_alignment="center"):
    st.caption(f"{state.start_date:%d %b %Y} – {state.end_date:%d %b %Y} · Newest first")
    if len(available) < len(catalogue):
        st.button("Show all dates", on_click=show_all_dates, type="tertiary")
if not matches:
    st.info("No announcements match these filters. Clear the filters or widen the date range."
            if available else "No announcements in this date range. Select a wider range.")
    st.stop()

with st.expander("Event dates and sources", on_change="rerun") as sources:
    if sources.open:
        st.caption("Dates follow the named announcement or milestone. Reported dates have secondary coverage only.")
        st.dataframe([
            {"Date": e["date"], "Event": e["label"], "Evidence": "Primary" if e["verified"] else "Reported",
             "Timing": "After close" if e["after_close"] else "On or next session",
             "Source": e["source"], "Context": e["related"], "Notes": e["note"]}
            for e in matches
        ], hide_index=True, width="stretch", column_config={
            "Source": st.column_config.LinkColumn(display_text="Open ↗"),
            "Context": st.column_config.LinkColumn(display_text="Open ↗"),
        })

universe = list(dict.fromkeys(get_ai_basket(state.basket)))
tickers = state.get("overview_stocks") if state.get("overview_basket") == state.basket else None

# Each thumbnail is embedded once per category, shared by every matching row.
styles = [
    f'.st-key-timeline [class*="st-key-event_{category}_"] button::before {{'
    f'background-color:{EVENT_COLORS[category]};background-image:url("{illustration_uri(category)}");}}'
    for category in {event["category"] for event in matches}
]
st.html("<style>" + "".join(styles) + "</style>")
with st.container(key="timeline", gap=None):
    for year_label, year_events in groupby(matches, key=lambda e: e["date"][:4]):
        st.header(year_label, anchor=False)
        for month, month_events in groupby(year_events, key=lambda e: e["date"][:7]):
            month_name = date.fromisoformat(month + "-01").strftime("%B")
            st.html(f'<h3 class="timeline-month">{month_name}</h3>')
            for event in month_events:
                category = event["category"]
                when = date.fromisoformat(event["date"])
                label = event["label"].replace("$", r"\$")
                if not event.get("verified", False):
                    label += " · Reported date"
                if date_counts[event["date"]] > 1:
                    label += " · Same date"
                if st.button(
                    f"**{when:%d %b}** {label} *{CATEGORIES[category]}*",
                    key=f"event_{category}_{event['date']}_{event['label']}",
                    type="tertiary", width="stretch",
                ):
                    open_study(event, tickers or universe[:5], from_timeline=True)
