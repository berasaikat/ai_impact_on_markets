"""The shared date filter and its uncommitted custom range."""
from datetime import date

import pandas as pd
import streamlit as st

from config import DEFAULT_START_DATE
from features.overview import zoom_periods


def chart_zoom(index, label, key):
    """Reset stale local zooms when the page range or available history shrinks."""
    options = zoom_periods(index)
    if not options:
        st.session_state.pop(key, None)
        return "Full period"
    options.append("Full period")
    if st.session_state.get(key) not in options:
        st.session_state[key] = "Full period"
    return st.segmented_control(label, options, required=True, key=key, label_visibility="collapsed")


def preset_ranges(today):
    """Inclusive calendar ranges, including month-end and leap-year adjustments."""
    def months_ago(n):
        return (pd.Timestamp(today) - pd.DateOffset(months=n)).date()

    return {
        "Past month": (months_ago(1), today),
        "Past 3 months": (months_ago(3), today),
        "Past 6 months": (months_ago(6), today),
        "Year to date": (today.replace(month=1, day=1), today),
        "Past year": (months_ago(12), today),
        "All history": (date.fromisoformat(DEFAULT_START_DATE), today),
    }


def set_period(name, dates):
    state = st.session_state
    state.period_name = name
    state.start_date, state.end_date = dates


def init_period():
    state = st.session_state
    if "period_name" not in state:
        if "start_date" in state and "end_date" in state:
            state.period_name = "Custom"
        else:
            state.period_name = "Past 3 months"
    if state.period_name != "Custom":
        set_period(state.period_name, preset_ranges(date.today())[state.period_name])


def _close():
    st.session_state.period_picker = False
    st.session_state.edit_period = False


def _select(name, dates):
    set_period(name, dates)
    _close()
    st.session_state.period_changed = True


def _edit():
    state = st.session_state
    state.edit_period = True
    state.draft_start, state.draft_end = state.start_date, state.end_date


def _apply():
    state = st.session_state
    if state.draft_start and state.draft_end and state.draft_start <= state.draft_end:
        _select("Custom", (state.draft_start, state.draft_end))


def _custom_form(today):
    with st.form("custom_period", border=False):
        for label, key in [("Start date", "draft_start"), ("End date", "draft_end")]:
            st.date_input(label, key=key, max_value=today, min_value=date(1970, 1, 1),
                          format="DD/MM/YYYY")
        state = st.session_state
        if not state.draft_start or not state.draft_end:
            st.error("Enter both dates.")
        elif state.draft_start > state.draft_end:
            st.error("The end date must be on or after the start date.")
        apply, cancel = st.columns(2)
        apply.form_submit_button("Apply", type="primary", width="stretch", on_click=_apply)
        cancel.form_submit_button("Cancel", width="stretch", on_click=_close)


@st.fragment
def date_picker():
    """Only reload the page when the user commits a range."""
    state = st.session_state
    if state.pop("period_changed", False):
        st.rerun()
    start, end = state.start_date, state.end_date
    dates = f"{start:%d %b %Y} – {end:%d %b %Y}"
    label = dates if state.period_name == "Custom" else state.period_name
    with st.popover(label, icon=":material/date_range:", key="period_picker",
                    width="stretch", on_change="rerun") as panel:
        if not panel.open:
            state.edit_period = False
            return
        with st.container(key="period_menu", gap="small"):
            st.markdown("**Custom dates**" if state.get("edit_period") else "**Date range**")
            st.caption(dates)
            if state.get("edit_period"):
                _custom_form(date.today())
                return
            for i, (name, bounds) in enumerate(preset_ranges(date.today()).items()):
                if i % 2 == 0:
                    row = st.columns(2, gap="small")
                row[i % 2].button(name, type="primary" if state.period_name == name else "secondary",
                                  width="stretch", on_click=_select, args=(name, bounds))
            st.button("Custom dates", icon=":material/calendar_month:", width="stretch",
                      type="primary" if state.period_name == "Custom" else "secondary",
                      on_click=_edit, key="custom_dates")
