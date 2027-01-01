"""Streamlit entry point: sign-in / landing pages, then the authenticated app."""

from pathlib import Path
from uuid import uuid4

import streamlit as st
from streamlit.errors import StreamlitSecretNotFoundError

from safebite_agent.config import MONGODB_DATABASE, MONGODB_URI
from safebite_agent.email_auth import AccountStoreError, EmailAccount, MongoAccountStore
from safebite_agent.profile_store import identity_key
from safebite_app.pt_version import language_switch, t, t_error
from safebite_app.styles import inject_styles, wordmark_html

_LOGO_PATH = Path(__file__).resolve().parent.parent / "assets" / "safebite-logo.png"


@st.cache_resource(show_spinner=False)
def _account_store() -> MongoAccountStore:
    return MongoAccountStore(MONGODB_URI, MONGODB_DATABASE)


def _email_login_callback() -> None:
    st.session_state.pop("_safebite_auth_error", None)
    try:
        account = _account_store().authenticate(
            st.session_state.get("login_email", ""),
            st.session_state.get("login_password", ""),
        )
        if account is None:
            st.session_state["_safebite_auth_error"] = (
                "Email or password is incorrect, or sign-in is temporarily locked."
            )
        else:
            st.session_state["_safebite_email_account_id"] = account.account_id
    except AccountStoreError as exc:
        st.session_state["_safebite_auth_error"] = str(exc)
    st.session_state["login_password"] = ""


def _email_register_callback() -> None:
    st.session_state.pop("_safebite_auth_error", None)
    email = st.session_state.get("register_email", "")
    password = st.session_state.get("register_password", "")
    password_confirm = st.session_state.get("register_password_confirm", "")
    if password != password_confirm:
        st.session_state["_safebite_auth_error"] = "The passwords do not match."
    else:
        try:
            account = _account_store().create_account(email, password)
            st.session_state["_safebite_email_account_id"] = account.account_id
        except AccountStoreError as exc:
            st.session_state["_safebite_auth_error"] = str(exc)
    st.session_state["register_password"] = ""
    st.session_state["register_password_confirm"] = ""


def _guest_login_callback() -> None:
    st.session_state.pop("_safebite_auth_error", None)
    st.session_state.pop("_safebite_email_account_id", None)
    st.session_state["_safebite_guest_id"] = uuid4().hex


def _auth_error() -> None:
    if auth_error := st.session_state.pop("_safebite_auth_error", None):
        st.error(t_error(auth_error))


def _render_centered_wordmark(width: int = 340) -> None:
    st.markdown(
        '<div style="width:100%;display:flex;justify-content:center;align-items:center">'
        f"{wordmark_html(width)}</div>",
        unsafe_allow_html=True,
    )


def _render_landing_page() -> None:
    with st.container(key="auth_root"), st.container(key="auth_landing"):
        _, center, _ = st.columns([1, 2, 1])
        with center:
            _render_centered_wordmark()
            st.markdown(
                f'<div class="landing-eyebrow">{t("FOOD LABELS, MADE CLEAR")}</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                '<div class="landing-copy">'
                + t(
                    "Check packaged-food labels against your allergy profile, "
                    "with clear evidence and results."
                )
                + "</div>",
                unsafe_allow_html=True,
            )
            if st.button(t("Get started"), type="primary", width="stretch", key="landing_start"):
                st.session_state["_safebite_auth_view"] = "login"
                st.rerun()
            st.markdown(
                '<p class="auth-muted" style="text-align:center;margin-top:1rem">'
                f'{t("Save your information by logging in, or continue as guest!")}</p>',
                unsafe_allow_html=True,
            )


def _render_login_page(auth_configured: bool) -> None:
    with st.container(key="auth_root"):
        _, center, _ = st.columns([1.1, 1.35, 1.1])
        with center, st.container(border=True, key="auth_card"):
            st.markdown(
                f'<div class="auth-eyebrow">{t("Please enter your details")}</div>',
                unsafe_allow_html=True,
            )
            st.markdown(
                f'<div class="auth-title">{t("Welcome back")}</div>', unsafe_allow_html=True
            )
            _auth_error()
            if st.session_state.pop("_safebite_forgot_notice", False):
                st.info(
                    t(
                        "Sorry, but we don't really do that... :/ "
                        "Try Google sign-in or contact the app administrator."
                    )
                )

            with st.form("email_login_form"):
                st.text_input(
                    t("Email address"),
                    key="login_email",
                    placeholder=t("Email address"),
                    label_visibility="collapsed",
                )
                st.text_input(
                    t("Password"),
                    type="password",
                    key="login_password",
                    placeholder=t("Password"),
                    label_visibility="collapsed",
                )
                st.form_submit_button(
                    t("Sign in"),
                    type="primary",
                    width="stretch",
                    on_click=_email_login_callback,
                )

            _, forgot_col = st.columns([1.3, 1])
            with forgot_col:
                if st.button(t("Forgot password?"), key="forgot_password", type="tertiary"):
                    st.session_state["_safebite_forgot_notice"] = True
                    st.rerun()

            st.markdown(
                f'<div class="auth-muted" style="text-align:center;margin:.6rem 0">{t("or")}</div>',
                unsafe_allow_html=True,
            )
            if not auth_configured:
                st.info(t("Google sign-in is not configured yet."))
            elif st.button(t("Sign in with Google"), width="stretch", key="google_login"):
                st.login()

            st.markdown(
                '<div class="auth-muted" style="text-align:center;margin-top:1.1rem">'
                f'{t("Don’t have an account?")}</div>',
                unsafe_allow_html=True,
            )
            if st.button(t("Sign up"), width="stretch", key="show_signup"):
                st.session_state["_safebite_auth_view"] = "signup"
                st.session_state.pop("_safebite_auth_error", None)
                st.rerun()

            if st.button(t("Continue as guest"), width="stretch", key="guest_login"):
                _guest_login_callback()
                st.rerun()


def _render_signup_page() -> None:
    with st.container(key="auth_root"):
        _, center, _ = st.columns([1.1, 1.35, 1.1])
        with center, st.container(border=True, key="auth_card"):
            st.markdown(
                f'<div class="auth-eyebrow">{t("Create your SafeBite account")}</div>',
                unsafe_allow_html=True,
            )
            st.markdown(f'<div class="auth-title">{t("Sign up")}</div>', unsafe_allow_html=True)
            _auth_error()
            st.caption(t("Use a password with at least 6 characters."))
            with st.form("email_register_form"):
                st.text_input(
                    t("Email address"),
                    key="register_email",
                    placeholder=t("Email address"),
                    label_visibility="collapsed",
                )
                st.text_input(
                    t("Password"),
                    type="password",
                    key="register_password",
                    placeholder=t("Password"),
                    label_visibility="collapsed",
                )
                st.text_input(
                    t("Confirm password"),
                    type="password",
                    key="register_password_confirm",
                    placeholder=t("Confirm password"),
                    label_visibility="collapsed",
                )
                st.form_submit_button(
                    t("Create account"),
                    type="primary",
                    width="stretch",
                    on_click=_email_register_callback,
                )
            st.caption(t("Don't worry, we won't be asking you to verify email ownership :)"))
            if st.button(t("Back to sign in"), key="back_to_login", type="tertiary"):
                st.session_state["_safebite_auth_view"] = "login"
                st.session_state.pop("_safebite_auth_error", None)
                st.rerun()


def run() -> None:
    st.set_page_config(
        page_title="SafeBite",
        page_icon=str(_LOGO_PATH),
        layout="wide",
    )
    inject_styles()

    try:
        auth_configured = bool(st.secrets.get("auth"))
    except (FileNotFoundError, StreamlitSecretNotFoundError):
        auth_configured = False

    google_logged_in = bool(getattr(st.user, "is_logged_in", False))
    guest_id = st.session_state.get("_safebite_guest_id")
    email_account: EmailAccount | None = None
    email_account_id = st.session_state.get("_safebite_email_account_id")
    if not guest_id and email_account_id:
        try:
            email_account = _account_store().get_account(str(email_account_id))
        except AccountStoreError as exc:
            st.error(t_error(str(exc)))
            st.stop()
        if email_account is None:
            st.session_state.pop("_safebite_email_account_id", None)

    if not guest_id and email_account is None and not google_logged_in:
        auth_view = st.session_state.setdefault("_safebite_auth_view", "landing")
        with st.container(key="auth_language", horizontal=True, horizontal_alignment="right"):
            language_switch()
        if auth_view == "landing":
            _render_landing_page()
        elif auth_view == "signup":
            _render_signup_page()
        else:
            _render_login_page(auth_configured)
        st.stop()

    if guest_id:
        user_key = f"guest:{guest_id}"
        user_email = t("Guest")
        auth_method = "guest"
    elif email_account is not None:
        user_key = identity_key("safebite-email-password", email_account.account_id)
        user_email = email_account.email
        auth_method = "email"
    else:
        user_claims = st.user.to_dict()
        user_key = identity_key(str(user_claims.get("iss", "")), str(user_claims.get("sub", "")))
        user_email = str(user_claims.get("email", "signed in"))
        auth_method = "google"

    from safebite_app.app_ui import render_app

    render_app(user_key=user_key, user_email=user_email, auth_method=auth_method)
