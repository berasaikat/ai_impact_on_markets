"""Shared navigation, filters and layout for AI Market Impact."""
from datetime import date

import streamlit as st
from dotenv import load_dotenv

load_dotenv()

from components.layout import apply_styles, page_header, sidebar_brand
from config import DEFAULT_START_DATE
from utils.cache import clear_all_caches


def main():
    st.set_page_config(page_title="Strata · AI Market Impact", layout="wide")
    groups = {
        "Discover": [
            st.Page("pages/1_overview.py", title="Market overview", icon=":material/home:", default=True),
            st.Page("pages/events.py", title="Events", icon=":material/calendar_month:"),
        ],
        "Research": [
            st.Page("pages/2_event_study.py", title="Event study", icon=":material/event:"),
            st.Page("pages/3_derivatives.py", title="Derivatives", icon=":material/layers:"),
            st.Page("pages/4_sector_heatmap.py", title="Sector heatmap", icon=":material/grid_view:"),
            st.Page("pages/5_sentiment.py", title="Sentiment", icon=":material/newspaper:"),
        ],
        "Experiment": [
            st.Page("pages/6_simulator.py", title="Portfolio simulator", icon=":material/account_balance_wallet:"),
        ],
    }
    page = st.navigation(groups, position="hidden")
    apply_styles()
    with st.sidebar:
        sidebar_brand()
        for group, pages in groups.items():
            st.caption(group.upper())
            for item in pages:
                st.page_link(item, width="stretch")
        st.divider()
        st.button("Refresh data", icon=":material/refresh:", on_click=clear_all_caches, width="stretch")

    if "start_date" not in st.session_state:
        st.session_state.start_date = date.fromisoformat(DEFAULT_START_DATE)
        st.session_state.end_date = date.today()

    with st.container(key="scope"):
        heading, basket, dates = st.columns([1.5, 1, 1.4], vertical_alignment="center")
        with heading:
            page_header(page.title)
        st.session_state.basket = basket.selectbox(
            "Basket", ["AI Pure-Play", "AI Adjacent", "Both"],
            key="basket_input", label_visibility="collapsed",
        )
        period = dates.date_input(
            "Date range", (st.session_state.start_date, st.session_state.end_date),
            key="global_date_range", label_visibility="collapsed", max_value=date.today(),
        )
    if len(period) != 2:
        st.info("Select a start and an end date to view the period.")
        st.stop()
    st.session_state.start_date, st.session_state.end_date = period
    page.run()


if __name__ == "__main__":
    main()
