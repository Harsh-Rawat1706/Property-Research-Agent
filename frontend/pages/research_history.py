import streamlit as st
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from frontend.services.api_client import APIError
from frontend.services.research_service import ResearchService
from frontend.utils.formatters import format_date


def research_history_page():
    st.markdown("## Research history")
    col1, col2 = st.columns([5, 1])
    with col2:
        refresh = st.button("Refresh", use_container_width=True)

    try:
        data = ResearchService().list_sessions(
            st.session_state.access_token,
            limit=100,
        )
    except APIError as error:
        st.error(str(error))
        return

    items = data.get("items", [])
    if not items:
        st.info("No research sessions found.")
        if st.button("Start your first research"):
            st.session_state.page = "New Research"
            st.rerun()
        return

    for item in items:
        with st.container(border=True):
            left, right = st.columns([4, 1])
            with left:
                st.markdown(f"**{item.get('title') or 'Untitled research'}**")
                st.caption(
                    f"{item.get('status', 'unknown').replace('_', ' ').title()} • "
                    f"Created {format_date(item.get('created_at'))}"
                )
            with right:
                status = item.get("status")
                label = "View report" if status in ("completed", "completed_with_warnings") else "Continue"
                if st.button(label, key=f"history-{item['thread_id']}"):
                    st.session_state.active_thread = item["thread_id"]
                    st.session_state.page = (
                        "Research Report"
                        if status in ("completed", "completed_with_warnings")
                        else "Research Progress"
                    )
                    st.rerun()
