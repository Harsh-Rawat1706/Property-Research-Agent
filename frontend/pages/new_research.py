import streamlit as st
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from frontend.services.api_client import APIError
from frontend.services.research_service import ResearchService
from frontend.utils.formatters import format_inr


def _build_query(budget, cities, localities, property_type, horizon, risk, details):
    parts = [
        f"My investment budget is INR {budget}.",
        f"My preferred cities are {', '.join(cities)}.",
    ]
    if localities:
        parts.append(f"My preferred localities are {', '.join(localities)}.")
    parts.append(f"I prefer a/an {property_type.replace('_', ' ')} property.")
    parts.append(f"My investment horizon is {horizon} years.")
    parts.append(f"My risk tolerance is {risk}.")
    if details.strip():
        parts.append(details.strip())
    return " ".join(parts)


def new_research_page():
    st.markdown("## Create investment research")
    st.caption("Provide your investment preferences. EstateIQ will use them to create and run a research session.")

    with st.form("investment_form"):
        st.markdown("### Investment budget")
        budget = st.number_input("Budget amount (INR)", min_value=100000, max_value=10000000000, value=6000000, step=100000)
        st.caption(format_inr(budget))

        st.markdown("### Location preferences")
        cities_text = st.text_input("Preferred cities", placeholder="Delhi, Gurugram")
        localities_text = st.text_input("Preferred localities (optional)", placeholder="Dwarka, Sector 57")

        st.markdown("### Property preferences")
        property_choice = st.selectbox(
            "Property type",
            ["Apartment", "Independent House", "Plot", "Commercial"],
        )
        property_type = property_choice.lower().replace(" ", "_")

        st.markdown("### Investment strategy")
        horizon = st.number_input("Investment horizon (years)", min_value=1, max_value=30, value=7)
        risk = st.selectbox("Risk tolerance", ["Low", "Medium", "High"], index=1)

        st.markdown("### Additional information")
        details = st.text_area(
            "Describe your requirements",
            placeholder="Good connectivity, future infrastructure development, and rental potential.",
            height=140,
        )
        submitted = st.form_submit_button("Create Investment Research", use_container_width=True)

    if submitted:
        cities = [city.strip() for city in cities_text.split(",") if city.strip()]
        localities = [locality.strip() for locality in localities_text.split(",") if locality.strip()]
        if not cities:
            st.error("Enter at least one preferred city.")
            return

        query = _build_query(
            int(budget), cities, localities, property_type,
            int(horizon), risk.lower(), details,
        )
        title = f"{property_choice} in {', '.join(cities)}"

        with st.spinner("Creating your research session..."):
            try:
                service = ResearchService()
                session = service.create_session(st.session_state.access_token, title)
                thread_id = session["thread_id"]
                st.session_state.active_thread = thread_id
                with st.spinner("Running EstateIQ research..."):
                    result = service.generate(st.session_state.access_token, thread_id, query)
                st.session_state.latest_research = result
                if result.get("status") == "needs_clarification":
                    st.session_state.page = "Research Progress"
                elif result.get("status") in ("completed", "completed_with_warnings"):
                    st.session_state.page = "Research Report"
                else:
                    st.session_state.page = "Research Progress"
                st.success("Research session started.")
                st.rerun()
            except APIError as error:
                st.error(str(error))
