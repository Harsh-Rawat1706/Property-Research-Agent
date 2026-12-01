import streamlit as st
from pathlib import Path
import sys

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from frontend.services.api_client import APIError
from frontend.services.research_service import ResearchService


STAGES = [
    ("Preference Extraction", ("created", "started")),
    ("Completeness Check", ("needs_clarification", "ready_for_research")),
    ("Locality Discovery", ("ready_for_research",)),
    ("Price Validation", ("localities_validated", "no_budget_validated_localities", "no_localities_found")),
    ("Research Planning", ("research_planned",)),
    ("Research Execution", ("research_completed", "research_partial", "research_failed")),
    ("Evidence Aggregation", ("research_completed", "research_partial", "completed", "completed_with_warnings")),
    ("Evidence Quality Evaluation", ("completed", "completed_with_warnings")),
    ("Report Generation", ("completed", "completed_with_warnings")),
]


def stage_states(status: str, research: dict):
    report = research.get("report")
    states = []
    status_index = {
        "started": 1,
        "needs_clarification": 1,
        "ready_for_research": 2,
        "no_localities_found": 3,
        "no_budget_validated_localities": 4,
        "localities_validated": 4,
        "research_planned": 5,
        "research_completed": 6,
        "research_partial": 6,
        "research_failed": 6,
        "completed": 8,
        "completed_with_warnings": 8,
    }
    current = status_index.get(status, 0)
    if report:
        current = 8
    for index, (name, _triggers) in enumerate(STAGES):
        if status == "failed" or status == "research_failed":
            state = "Failed" if index == current else ("Completed" if index < current else "Pending")
        elif index < current:
            state = "Completed"
        elif index == current:
            state = "In Progress" if status not in ("needs_clarification",) else "Completed"
        else:
            state = "Pending"
    # Re-evaluate the clarification stage explicitly.
        states.append((name, state))
    return states


def research_progress_page():
    thread_id = st.session_state.active_thread
    st.markdown("## Research progress")
    if not thread_id:
        st.info("Select or create a research session to see progress.")
        if st.button("Create new research"):
            st.session_state.page = "New Research"
            st.rerun()
        return

    token = st.session_state.access_token
    try:
        detail = ResearchService().get_session(token, thread_id)
        research = detail.get("research") or {}
    except APIError as error:
        st.error(str(error))
        return

    status = research.get("status") or detail.get("status") or "running"
    col_status, col_refresh = st.columns([4, 1])
    with col_status:
        st.markdown(f'<span class="status-pill">{status.replace("_", " ").title()}</span>', unsafe_allow_html=True)
    with col_refresh:
        if st.button("Refresh", use_container_width=True):
            st.rerun()

    if status == "needs_clarification":
        st.markdown('<div class="warning-box">Clarification is required before research can continue.</div>', unsafe_allow_html=True)
        missing = research.get("missing_fields") or []
        if missing:
            st.write("Missing information:")
            st.write(", ".join(str(field) for field in missing))
        message = research.get("message") or "Please provide the missing investment preferences."
        st.write(message)
        answer = st.text_area("Your answer", height=120)
        if st.button("Submit clarification", type="primary"):
            if not answer.strip():
                st.error("Enter an answer.")
            else:
                try:
                    with st.spinner("Resuming research..."):
                        resumed = ResearchService().resume(token, thread_id, answer.strip())
                    st.session_state.latest_research = resumed
                    st.success("Clarification submitted.")
                    if resumed.get("status") in ("completed", "completed_with_warnings"):
                        st.session_state.page = "Research Report"
                    st.rerun()
                except APIError as error:
                    st.error(str(error))

    for name, state in stage_states(status, research):
        icon = "●"
        color = "#697268"
        if state == "Completed":
            icon, color = "✓", "#246b47"
        elif state == "In Progress":
            icon, color = "◉", "#b57a16"
        elif state == "Failed":
            icon, color = "×", "#b42318"
        st.markdown(
            f'<div class="estate-card" style="padding:12px 16px;margin-bottom:8px">'
            f'<span style="color:{color};font-weight:700;margin-right:10px">{icon}</span>'
            f'<strong>{name}</strong> &nbsp; <span style="color:{color}">{state}</span></div>',
            unsafe_allow_html=True,
        )

    if research.get("errors"):
        st.markdown('<div class="warning-box">', unsafe_allow_html=True)
        for error in research["errors"]:
            st.write(error)
        st.markdown("</div>", unsafe_allow_html=True)

    if status in ("completed", "completed_with_warnings"):
        if st.button("View research report", type="primary"):
            st.session_state.page = "Research Report"
            st.rerun()
