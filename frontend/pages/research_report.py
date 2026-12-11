from pathlib import Path
import re
import sys

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from frontend.components.report_renderer import render_report
from frontend.components.report_pdf import build_report_pdf
from frontend.services.api_client import APIError
from frontend.services.research_service import ResearchService


def research_report_page():
    thread_id = st.session_state.active_thread
    st.markdown("## Investment research report")

    if not thread_id:
        st.info("Select a research session to view its report.")
        return

    try:
        detail = ResearchService().get_session(
            st.session_state.access_token,
            thread_id,
        )
    except APIError as error:
        st.error(str(error))
        return

    research = detail.get("research") or {}
    report = research.get("report")
    if not report:
        st.info("The final report is not available yet.")
        if st.button("View research progress"):
            st.session_state.page = "Research Progress"
            st.rerun()
        return

    preferences = research.get("preferences") or report.get("investment_profile") or {}
    locality_slug = re.sub(
        r"[^a-z0-9]+",
        "-",
        str(report.get("locality") or "research-report").lower(),
    ).strip("-") or "research-report"
    st.download_button(
        "Download report as PDF",
        data=build_report_pdf(report, preferences=preferences),
        file_name=f"estateiq-{locality_slug}.pdf",
        mime="application/pdf",
        use_container_width=True,
    )
    render_report(report, preferences=preferences)
