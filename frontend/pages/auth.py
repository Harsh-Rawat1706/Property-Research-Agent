import re
from pathlib import Path
import sys

import streamlit as st

PROJECT_ROOT = Path(__file__).resolve().parents[2]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from frontend.services.api_client import APIError
from frontend.services.auth_service import AuthService
from frontend.utils.session_manager import set_authenticated


EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def login_page():
    st.markdown("## Welcome back")
    st.caption("Sign in to continue your property research.")

    with st.form("login_form"):
        email = st.text_input("Email", placeholder="you@example.com")
        password = st.text_input("Password", type="password")
        submitted = st.form_submit_button("Sign in", use_container_width=True)

    if submitted:
        if not email or not EMAIL_PATTERN.match(email):
            st.error("Enter a valid email address.")
        elif not password:
            st.error("Enter your password.")
        else:
            with st.spinner("Signing in..."):
                try:
                    result = AuthService().login(email.strip().lower(), password)
                    set_authenticated(result["access_token"], result["user"])
                    st.success("Signed in successfully.")
                    st.rerun()
                except APIError as error:
                    st.error(str(error))

    if st.button("Create an EstateIQ account", use_container_width=True):
        st.session_state.page = "Register"
        st.rerun()


def register_page():
    st.markdown("## Create your account")
    st.caption("Start building evidence-based property investment reports.")

    with st.form("register_form"):
        full_name = st.text_input("Full name")
        email = st.text_input("Email", placeholder="you@example.com")
        password = st.text_input("Password", type="password")
        confirm_password = st.text_input("Confirm password", type="password")
        submitted = st.form_submit_button("Create account", use_container_width=True)

    if submitted:
        errors = []
        if not full_name.strip():
            errors.append("Enter your full name.")
        if not EMAIL_PATTERN.match(email):
            errors.append("Enter a valid email address.")
        if len(password) < 12:
            errors.append("Password must be at least 12 characters.")
        if not any(char.islower() for char in password):
            errors.append("Password must include a lowercase letter.")
        if not any(char.isupper() for char in password):
            errors.append("Password must include an uppercase letter.")
        if not any(char.isdigit() for char in password):
            errors.append("Password must include a number.")
        if password != confirm_password:
            errors.append("Passwords do not match.")
        if errors:
            for error in errors:
                st.error(error)
        else:
            with st.spinner("Creating account..."):
                try:
                    AuthService().register(full_name.strip(), email.strip().lower(), password)
                    st.success("Account created. You can now sign in.")
                    st.session_state.page = "Login"
                except APIError as error:
                    st.error(str(error))

    if st.button("Already have an account? Sign in", use_container_width=True):
        st.session_state.page = "Login"
        st.rerun()
