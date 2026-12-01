from pathlib import Path
import sys

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from frontend.pages.auth import login_page, register_page
from frontend.pages.dashboard import dashboard_page
from frontend.pages.new_research import new_research_page
from frontend.pages.research_history import research_history_page
from frontend.pages.research_progress import research_progress_page
from frontend.pages.research_report import research_report_page
from frontend.services.api_client import APIError
from frontend.services.auth_service import AuthService
from frontend.services.research_service import ResearchService
from frontend.utils.session_manager import clear_authenticated, init_session


st.set_page_config(
    page_title="EstateIQ",
    page_icon="🏠",
    layout="wide",
)

css_path = Path(__file__).parent / "styles" / "main.css"
if css_path.exists():
    st.markdown(f"<style>{css_path.read_text(encoding='utf-8')}</style>", unsafe_allow_html=True)

init_session()


def profile_page():
    st.markdown("## Profile")
    user = st.session_state.user or {}
    st.markdown(
        f'<div class="estate-card"><strong>{user.get("full_name", "User")}</strong>'
        f'<br>{user.get("email", "")}</div>',
        unsafe_allow_html=True,
    )
    try:
        result = ResearchService().get_preferences(st.session_state.access_token)
        st.markdown('<div class="section-title">Saved investment preferences</div>', unsafe_allow_html=True)
        st.json(result.get("preferences", {}))
    except APIError as error:
        if getattr(error, "status_code", None) == 404:
            st.info("No saved investment preferences yet.")
        else:
            st.error(str(error))


if not st.session_state.authenticated:
    left, right = st.columns([1, 1], gap="large")
    with left:
        st.markdown(
            '<div class="hero"><h1>EstateIQ</h1>'
            '<p>Evidence-based real estate research and investment assistance.</p></div>',
            unsafe_allow_html=True,
        )
    with right:
        if st.session_state.page == "Register":
            register_page()
        else:
            login_page()
else:
    with st.sidebar:
        st.markdown("## EstateIQ")
        st.caption("Investment research")
        navigation_pages = [
            "Dashboard",
            "New Research",
            "Research History",
            "Profile",
            "Research Progress",
            "Research Report",
        ]
        page = st.radio(
            "Navigate",
            navigation_pages,
            index=navigation_pages.index(
                st.session_state.page
                if st.session_state.page in navigation_pages
                else "Dashboard"
            ),
            label_visibility="collapsed",
        )
        st.session_state.page = page
        st.divider()
        user = st.session_state.user or {}
        st.caption(user.get("email", ""))
        if st.button("Logout", use_container_width=True):
            try:
                AuthService().logout(st.session_state.access_token)
            except APIError:
                pass
            clear_authenticated()
            st.rerun()

    if st.session_state.page == "Dashboard":
        dashboard_page()
    elif st.session_state.page == "New Research":
        new_research_page()
    elif st.session_state.page == "Research History":
        research_history_page()
    elif st.session_state.page == "Profile":
        profile_page()
    elif st.session_state.page == "Research Progress":
        research_progress_page()
    elif st.session_state.page == "Research Report":
        research_report_page()
