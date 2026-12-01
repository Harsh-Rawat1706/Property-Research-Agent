import streamlit as st
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from frontend.services.api_client import APIError
from frontend.services.research_service import ResearchService
from frontend.utils.formatters import format_date


def dashboard_page():
    user = st.session_state.user or {}
    token = st.session_state.access_token
    name = user.get("full_name", "Investor")

    st.markdown(
        f'<div class="hero"><h1>Welcome, {name}</h1>'
        '<p>Make smarter property investment decisions with EstateIQ.</p></div>',
        unsafe_allow_html=True,
    )

    if st.button("Start New Research", type="primary"):
        st.session_state.page = "New Research"
        st.rerun()

    try:
        data = ResearchService().list_sessions(token, limit=100)
    except APIError as error:
        st.error(str(error))
        data = {"items": [], "total": 0}

    items = data.get("items", [])
    completed = sum(1 for item in items if item.get("status") in ("completed", "completed_with_warnings"))
    pending = sum(1 for item in items if item.get("status") not in ("completed", "completed_with_warnings", "failed"))

    col1, col2, col3, col4 = st.columns(4)
    metrics = [
        ("Total sessions", len(items)),
        ("Completed reports", completed),
        ("Pending research", pending),
        ("Latest activity", format_date(items[0].get("updated_at")) if items else "No activity"),
    ]
    for column, (label, value) in zip((col1, col2, col3, col4), metrics):
        with column:
            st.markdown(
                f'<div class="estate-card"><div class="metric-label">{label}</div>'
                f'<div class="metric-value">{value}</div></div>',
                unsafe_allow_html=True,
            )

    st.markdown('<div class="section-title">Recent research</div>', unsafe_allow_html=True)
    if not items:
        st.info("You do not have any research sessions yet.")
    else:
        for item in items[:5]:
            with st.container(border=True):
                left, right = st.columns([4, 1])
                with left:
                    st.markdown(f"**{item.get('title') or 'Untitled research'}**")
                    st.caption(f"{item.get('status', 'unknown')} • {format_date(item.get('created_at'))}")
                with right:
                    if st.button("Open", key=f"open-{item['thread_id']}"):
                        st.session_state.active_thread = item["thread_id"]
                        status = item.get("status")
                        st.session_state.page = "Research Report" if status in ("completed", "completed_with_warnings") else "Research Progress"
                        st.rerun()
