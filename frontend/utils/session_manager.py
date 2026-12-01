import streamlit as st


def init_session():
    defaults = {
        "authenticated": False,
        "access_token": None,
        "user": None,
        "page": "Login",
        "active_thread": None,
        "clarification_answer": "",
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def set_authenticated(token: str, user: dict):
    st.session_state.access_token = token
    st.session_state.user = user
    st.session_state.authenticated = True
    st.session_state.page = "Dashboard"


def clear_authenticated():
    for key in ("access_token", "user", "active_thread", "clarification_answer"):
        st.session_state[key] = None
    st.session_state.authenticated = False
    st.session_state.page = "Login"
