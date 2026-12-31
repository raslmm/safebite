"""Streamlit chat interface for the SafeBite typed-label prototype."""

import base64
import hashlib
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

import streamlit as st

from safebite_agent.agent import ask, basic_reply
from safebite_agent.allergen_reference import EU_ALLERGEN_CATALOG
from safebite_agent.config import MONGODB_DATABASE, MONGODB_URI
from safebite_agent.email_auth import AccountStoreError, EmailAccount, MongoAccountStore
from safebite_agent.i18n import (
    LANGUAGE_NAMES,
    Language,
    language_from_locale,
    translate,
)
from safebite_agent.profile_store import (
    MongoProfileStore,
    ProfileStoreError,
    StoredGood,
    identity_key,
)
from safebite_agent.product_scanner import ProductScanError, extract_label_from_image
from safebite_agent.profile_intake import explicit_allergy_additions
from safebite_agent.schemas import AllergenId, AllergenProfile, LabelExtraction, RiskAssessment

_STATE_LABELS = {
    "risk_found": "Risk found",
    "possible_risk": "Possible risk",
    "no_match_found_in_readable_text": "No match found in readable text",
    "cannot_assess": "Cannot assess",
}
_ALLERGENS_BY_ID = {item.allergen_id: item for item in EU_ALLERGEN_CATALOG.allergens}
_LOGO_PATH = Path(__file__).resolve().parent / "assets" / "safebite-logo.png"
_WORDMARK_PATH = Path(__file__).resolve().parent / "assets" / "safebite-wordmark.svg"
_GOOGLE_ICON_PATH = Path(__file__).resolve().parent / "assets" / "google-g.svg"


# Typed or chosen values that must survive a language change, because Streamlit can treat a
# widget with a new label as a new, empty widget.
_KEEP_ON_LANGUAGE_CHANGE = (
    "login_email",
    "register_email",
    "profile_widget",
    "profile_consent",
    "previous_good",
    "product_name_input",
    "product_code_input",
    "ingredients_input",
    "contains_input",
    "may_contain_input",
    "label_language",
    "label_review_confirmed",
    "save_goods_consent",
)


def _language() -> Language:
    """The interface language: the user's choice, or the browser's language at first."""
    if "_language" not in st.session_state:
        st.session_state["_language"] = language_from_locale(st.context.locale)
    return st.session_state["_language"]


def t(text: str, **values: str) -> str:
    """Show fixed app text in the interface language."""
    return translate(text, _language(), **values)


def _change_language(widget_key: str) -> None:
    st.session_state["_language"] = st.session_state[widget_key]
    st.session_state["_language_chosen"] = True
    for key in list(st.session_state):
        if key in _KEEP_ON_LANGUAGE_CHANGE or str(key).startswith("scan_input_mode_"):
            st.session_state[key] = st.session_state[key]


def _language_picker() -> None:
    """Language choice for the pages shown before sign-in."""
    st.session_state["auth_language"] = _language()
    _, picker = st.columns([3, 1])
    with picker:
        st.selectbox(
            t("Language"),
            options=list(LANGUAGE_NAMES),
            format_func=lambda code: LANGUAGE_NAMES[code],
            key="auth_language",
            label_visibility="collapsed",
            on_change=_change_language,
            args=("auth_language",),
        )


def _translate_streamlit_text() -> None:
    """Replace text built into Streamlit's own widgets, which has no translation setting."""
    if _language() != "pt":
        return
    st.markdown(
        """<style>
        [data-testid="stFileUploaderDropzone"] button p,
        [data-testid="stFileUploaderDropzoneInstructions"] span,
        [data-testid="stCameraInputButton"],
        [data-testid="stCameraInputWebcamComponent"] p,
        [data-testid="stCameraInputWebcamComponent"] p a { font-size: 0 !important; }
        [data-testid="stFileUploaderDropzone"] button p::after,
        [data-testid="stFileUploaderDropzoneInstructions"] span::after,
        [data-testid="stCameraInputButton"]::after,
        [data-testid="stCameraInputWebcamComponent"] p::before,
        [data-testid="stCameraInputWebcamComponent"] p a::after { font-size: .875rem; }
        [data-testid="stFileUploaderDropzone"] button p::after { content: "Carregar"; }
        [data-testid="stFileUploaderDropzoneInstructions"] span::after {
            content: "10 MB por ficheiro • JPG, PNG";
        }
        [data-testid="stCameraInputButton"]::after { content: "Limpar fotografia"; }
        [data-testid="stCameraInputWebcamComponent"] [data-testid="stCameraInputButton"]::after {
            content: "Tirar fotografia";
        }
        [data-testid="stCameraInputWebcamComponent"] p::before {
            content: "Esta aplicação pretende utilizar a sua câmara. ";
        }
        [data-testid="stCameraInputWebcamComponent"] p a::after {
            content: "Saiba como permitir o acesso.";
        }
        [data-testid="InputInstructions"] { display: none; }
        </style>""",
        unsafe_allow_html=True,
    )


def _allergen_name(allergen_id: AllergenId) -> str:
    allergen = _ALLERGENS_BY_ID[allergen_id]
    return allergen.name_pt if _language() == "pt" else allergen.name_en


def _allergen_label(allergen_id: AllergenId) -> str:
    allergen = _ALLERGENS_BY_ID[allergen_id]
    if _language() == "pt":
        return allergen.name_pt
    return f"{allergen.name_en} / {allergen.name_pt}"


def _message_text(message: dict[str, Any]) -> str:
    """Chat text; the app's own replies follow the interface language."""
    if message["role"] == "user":
        return message["content"]
    if allergens := message.get("allergens"):
        names = ", ".join(_allergen_name(AllergenId(value)) for value in allergens)
        return t(message["content"], names=names)
    return t(message["content"])


@st.cache_resource(show_spinner=False)
def _profile_store() -> MongoProfileStore:
    store = MongoProfileStore(MONGODB_URI, MONGODB_DATABASE)
    store.ping()
    return store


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


def _auth_styles() -> None:
    google_icon_data = base64.b64encode(_GOOGLE_ICON_PATH.read_bytes()).decode("ascii")
    st.markdown(
        """<style>
        [data-testid="stAppViewContainer"] {
            --auth-bg: #f4f6fa;
            --auth-surface: #ffffff;
            --auth-text: #282d38;
            --auth-muted: #687486;
            --auth-border: #e1e6ee;
            --auth-input: #ffffff;
            --auth-input-text: #303642;
            --auth-input-border: #d8dde6;
            --auth-shadow: rgba(24, 39, 75, .08);
            background:
                radial-gradient(circle at 12% 18%, rgba(56, 121, 248, .10), transparent 23rem),
                radial-gradient(circle at 88% 84%, rgba(45, 170, 115, .10), transparent 25rem),
                var(--auth-bg);
            color: var(--auth-text);
        }
        @media (prefers-color-scheme: dark) {
            [data-testid="stAppViewContainer"] {
                --auth-bg: #0b1118;
                --auth-surface: #151d27;
                --auth-text: #eef3f8;
                --auth-muted: #a7b2c1;
                --auth-border: #2b394a;
                --auth-input: #0f1720;
                --auth-input-text: #edf3fa;
                --auth-input-border: #344355;
                --auth-shadow: rgba(0, 0, 0, .34);
                background:
                    radial-gradient(circle at 12% 18%, rgba(56, 121, 248, .16), transparent 23rem),
                    radial-gradient(circle at 88% 84%, rgba(45, 170, 115, .12), transparent 25rem),
                    var(--auth-bg);
                color: var(--auth-text);
            }
        }
        [data-testid="stHeader"] { background: transparent; }
        [data-testid="stSidebar"] { display: none; }
        [data-testid="stImage"] { display: flex; justify-content: center; }
        [data-testid="stImage"] img { margin-left: auto; margin-right: auto; }
        .main .block-container {
            max-width: 1100px;
            padding-top: 3.5rem;
            padding-bottom: 4rem;
        }
        [data-testid="stVerticalBlockBorderWrapper"] {
            background: var(--auth-surface);
            border: 1px solid var(--auth-border);
            border-radius: 14px;
            box-shadow: 0 16px 42px var(--auth-shadow);
        }
        .main .block-container,
        .main .block-container p,
        .main .block-container label,
        .main .block-container [data-testid="stMarkdownContainer"] {
            color: var(--auth-text);
        }
        .main .block-container [data-testid="stCaptionContainer"] {
            color: var(--auth-muted);
        }
        [data-testid="stTextInput"] input {
            min-height: 2.7rem;
            border-radius: 7px;
            background: var(--auth-input);
            color: var(--auth-input-text);
            border-color: var(--auth-input-border);
        }
        [data-testid="stTextInput"] input::placeholder {
            color: var(--auth-muted);
            opacity: 1;
        }
        [data-testid="stTextInput"] label { color: var(--auth-muted); }
        [data-testid="stFormSubmitButton"] button[kind="primary"],
        div.stButton > button[kind="primary"] {
            min-height: 2.8rem;
            border-radius: 7px;
            background: #3978f6;
            border-color: #3978f6;
            color: #ffffff;
            font-weight: 600;
        }
        [data-testid="stFormSubmitButton"] button[kind="primary"]:hover,
        div.stButton > button[kind="primary"]:hover {
            background: #2867e5;
            border-color: #2867e5;
        }
        div.stButton > button[kind="secondary"] {
            min-height: 2.7rem;
            border-radius: 7px;
            background: var(--auth-surface);
            border-color: var(--auth-input-border);
            color: var(--auth-text);
        }
        div.stButton > button[kind="tertiary"] {
            color: var(--auth-muted);
        }
        .st-key-google_login button [data-testid="stMarkdownContainer"] {
            display: flex;
            align-items: center;
            justify-content: center;
            gap: .6rem;
        }
        .st-key-google_login button [data-testid="stMarkdownContainer"] p { margin: 0; }
        .st-key-google_login button [data-testid="stMarkdownContainer"]::before {
            content: "";
            display: inline-block;
            width: 19px;
            height: 19px;
            flex: 0 0 19px;
            background: center / contain no-repeat url("__GOOGLE_ICON__");
        }
        .auth-eyebrow {
            color: var(--auth-muted);
            font-size: .9rem;
            margin-bottom: .1rem;
        }
        .auth-title {
            color: var(--auth-text);
            font-size: 2rem;
            font-weight: 700;
            letter-spacing: -.035em;
            line-height: 1.2;
            margin: 0 0 1.4rem 0;
        }
        .auth-muted { color: var(--auth-muted); font-size: .9rem; }
        .landing-copy {
            max-width: 660px;
            margin: .5rem auto 1.6rem auto;
            color: var(--auth-muted);
            font-size: 1.15rem;
            line-height: 1.65;
            text-align: center;
        }
        .landing-eyebrow {
            color: #3978f6;
            font-size: .78rem;
            font-weight: 700;
            letter-spacing: .16em;
            text-align: center;
            margin-top: 0.6rem;
        }
        </style>""".replace("__GOOGLE_ICON__", f"data:image/svg+xml;base64,{google_icon_data}"),
        unsafe_allow_html=True,
    )


def _auth_error() -> None:
    if auth_error := st.session_state.pop("_safebite_auth_error", None):
        st.error(t(auth_error))


def _render_centered_wordmark(width: int = 340) -> None:
    image_data = base64.b64encode(_WORDMARK_PATH.read_bytes()).decode("ascii")
    st.markdown(
        f'<div style="width:100%;display:flex;justify-content:center;align-items:center">'
        f'<img src="data:image/svg+xml;base64,{image_data}" alt="SafeBite" '
        f'style="display:block;width:min({width}px,100%);height:auto;margin:0 auto"></div>',
        unsafe_allow_html=True,
    )


def _render_landing_page() -> None:
    _auth_styles()
    st.markdown(
        """<style>
        .main .block-container {
            min-height: calc(100vh - 5rem);
            display: flex;
            flex-direction: column;
            justify-content: center;
            padding-top: 1rem;
            padding-bottom: 1rem;
        }
        </style>""",
        unsafe_allow_html=True,
    )
    _language_picker()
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
        if st.button(
            t("Get started"), type="primary", use_container_width=True, key="landing_start"
        ):
            st.session_state["_safebite_auth_view"] = "login"
            st.rerun()
        st.markdown(
            '<p class="auth-muted" style="text-align:center;margin-top:1rem">'
            + t("Save your information by logging in, or continue as guest!")
            + "</p>",
            unsafe_allow_html=True,
        )


def _render_login_page(auth_configured: bool) -> None:
    _auth_styles()
    _language_picker()
    _, center, _ = st.columns([1.1, 1.35, 1.1])
    with center, st.container(border=True):
        st.markdown(
            f'<div class="auth-eyebrow">{t("Please enter your details")}</div>',
            unsafe_allow_html=True,
        )
        st.markdown(f'<div class="auth-title">{t("Welcome back")}</div>', unsafe_allow_html=True)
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
                use_container_width=True,
                on_click=_email_login_callback,
            )

        _, forgot_col = st.columns([1, 3] if _language() == "pt" else [1.3, 1])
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
        elif st.button(t("Sign in with Google"), use_container_width=True, key="google_login"):
            st.login()

        st.markdown(
            '<div class="auth-muted" style="text-align:center;margin-top:1.1rem">'
            + t("Don’t have an account?")
            + "</div>",
            unsafe_allow_html=True,
        )
        if st.button(t("Sign up"), use_container_width=True, key="show_signup"):
            st.session_state["_safebite_auth_view"] = "signup"
            st.session_state.pop("_safebite_auth_error", None)
            st.rerun()

        if st.button(t("Continue as guest"), use_container_width=True, key="guest_login"):
            _guest_login_callback()
            st.rerun()


def _render_signup_page() -> None:
    _auth_styles()
    _language_picker()
    _, center, _ = st.columns([1.1, 1.35, 1.1])
    with center, st.container(border=True):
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
                use_container_width=True,
                on_click=_email_register_callback,
            )
        st.caption(t("Don't worry, we won't be asking you to verify email ownership :)"))
        if st.button(t("Back to sign in"), key="back_to_login", type="tertiary"):
            st.session_state["_safebite_auth_view"] = "login"
            st.session_state.pop("_safebite_auth_error", None)
            st.rerun()


def _clear_session() -> None:
    st.session_state.pop("label_data", None)
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "Your chat and label session have been cleared. Add a label when you are ready.",
        }
    ]


def _show_assessment(data: dict[str, Any] | None) -> None:
    if data is None:
        return

    assessment = RiskAssessment.model_validate(data)
    state = assessment.state
    with st.container(border=True):
        if state == "risk_found":
            st.error(f"**{t(_STATE_LABELS[state])}**")
        elif state == "possible_risk":
            st.warning(f"**{t(_STATE_LABELS[state])}**")
        elif state == "cannot_assess":
            st.info(f"**{t(_STATE_LABELS[state])}**")
        else:
            st.info(f"**{t(_STATE_LABELS[state])}**")

        st.write(t(assessment.explanation))
        shown_allergens: set[AllergenId] = set()
        for evidence in assessment.evidence:
            if evidence.allergen_id in shown_allergens:
                continue
            shown_allergens.add(evidence.allergen_id)
            st.markdown(f"> {evidence.quote}")
            st.caption(
                f"{_allergen_label(evidence.allergen_id)} · "
                f"{t(evidence.evidence_type.replace('_', ' '))} · "
                f"{t('Annex II')} ({evidence.source_version})"
            )


def _save_label() -> None:
    if not st.session_state.get("label_review_confirmed", False):
        st.session_state.label_error = "Review the full package label and confirm it before saving."
        return
    ingredients = st.session_state.get("ingredients_input", "").strip()
    if not ingredients:
        st.session_state.label_error = "Enter the full ingredient list before saving the label."
        return

    extraction = LabelExtraction(
        language=st.session_state.label_language,
        ingredients_text=ingredients,
        contains_text=st.session_state.get("contains_input", "").strip() or None,
        may_contain_text=st.session_state.get("may_contain_input", "").strip() or None,
        # Saving requires an explicit review confirmation; resolved OCR uncertainty is cleared.
        uncertain_fields=[],
        is_complete=True,
        human_reviewed=True,
    )
    st.session_state.label_data = extraction.model_dump(mode="json")
    st.session_state.pop("label_error", None)


def _restore_scanned_good() -> None:
    good_id = st.session_state.get("previous_good")
    good = st.session_state.get("previous_goods_by_id", {}).get(good_id)
    if good is None:
        return
    st.session_state["product_name_input"] = good.name
    st.session_state["product_code_input"] = good.product_code
    st.session_state["ingredients_input"] = good.ingredients_text
    st.session_state["contains_input"] = good.contains_text
    st.session_state["may_contain_input"] = good.may_contain_text
    st.session_state["label_language"] = good.language
    st.session_state["scan_uncertain_fields"] = []
    st.session_state["label_review_confirmed"] = False
    st.session_state["confirm_remove_previous_good"] = False
    st.session_state["active_label_source"] = "previous scan"
    st.session_state.pop("label_data", None)
    st.session_state.pop("label_error", None)


def _delete_previous_good() -> None:
    good_id = st.session_state.get("previous_good")
    good = st.session_state.get("previous_goods_by_id", {}).get(good_id)
    if good is None:
        return
    if st.session_state.get("active_auth_method") == "guest":
        st.session_state["guest_scanned_goods"] = [
            item
            for item in st.session_state.get("guest_scanned_goods", [])
            if item.good_id != good_id
        ]
    else:
        try:
            _profile_store().delete_scanned_good(st.session_state["active_user_key"], good_id)
        except ProfileStoreError as exc:
            st.session_state["history_error"] = str(exc)
            return
    st.session_state["previous_good"] = ""
    st.session_state["confirm_remove_previous_good"] = False
    st.session_state.pop("history_error", None)
    st.session_state["history_notice"] = "Removed the saved scan."


def _delete_saved_profile() -> None:
    try:
        _profile_store().delete(st.session_state["active_user_key"])
    except ProfileStoreError as exc:
        st.session_state["profile_delete_notice"] = ("error", str(exc))
        return
    st.session_state["profile_widget"] = []
    st.session_state["profile_consent"] = False
    st.session_state["confirm_delete_profile"] = False
    st.session_state["profile_delete_notice"] = ("success", "Saved profile deleted.")


def _confirm_allergen_additions() -> None:
    additions = st.session_state.get("pending_allergen_additions", [])
    current = [AllergenId(value) for value in st.session_state.get("profile_widget", [])]
    merged = list(dict.fromkeys([*current, *[AllergenId(value) for value in additions]]))
    st.session_state["profile_widget"] = [item.value for item in merged]
    st.session_state.pop("pending_allergen_additions", None)

    auth_method = st.session_state.get("active_auth_method", "guest")
    if auth_method == "guest":
        st.session_state["profile_update_notice"] = (
            "Added to your active allergy selection for this guest session."
        )
    elif st.session_state.get("profile_consent"):
        try:
            _profile_store().save(
                st.session_state["active_user_key"],
                AllergenProfile(selected_allergens=merged),
                st.session_state.get("profile_language", "en"),
            )
            st.session_state["profile_update_notice"] = "Allergy added and saved to your account."
        except ProfileStoreError as exc:
            st.session_state["profile_update_notice"] = t(
                "Added to the active selection, but the account save failed: {error}",
                error=t(str(exc)),
            )
    else:
        st.session_state["profile_update_notice"] = (
            "Added to your active selection. Agree to profile storage and choose Save profile "
            "in the sidebar to keep this change for future sessions."
        )


def _decline_allergen_additions() -> None:
    st.session_state.pop("pending_allergen_additions", None)


st.set_page_config(
    page_title="SafeBite",
    page_icon=str(_LOGO_PATH),
    layout="wide",
)
_translate_streamlit_text()

try:
    auth_configured = bool(st.secrets.get("auth"))
except FileNotFoundError:
    auth_configured = False

google_logged_in = bool(getattr(st.user, "is_logged_in", False))
guest_id = st.session_state.get("_safebite_guest_id")
email_account: EmailAccount | None = None
email_account_id = st.session_state.get("_safebite_email_account_id")
if not guest_id and email_account_id:
    try:
        email_account = _account_store().get_account(str(email_account_id))
    except AccountStoreError as exc:
        st.error(t(str(exc)))
        st.stop()
    if email_account is None:
        st.session_state.pop("_safebite_email_account_id", None)

if not guest_id and email_account is None and not google_logged_in:
    auth_view = st.session_state.setdefault("_safebite_auth_view", "landing")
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
    user_email = str(user_claims.get("email", t("signed in")))
    auth_method = "google"

stored_profile = None
store: MongoProfileStore | None = None
if auth_method != "guest":
    try:
        store = _profile_store()
        stored_profile = store.load(user_key)
    except ProfileStoreError as exc:
        st.error(t(str(exc)))
        st.info(t("Check docs/LOGIN_AND_MONGODB.md for login and database setup."))
        st.stop()

st.session_state["active_auth_method"] = auth_method
if auth_method == "guest":
    st.session_state.setdefault("guest_scanned_goods", [])
    saved_goods: list[StoredGood] = st.session_state["guest_scanned_goods"]
else:
    try:
        assert store is not None
        saved_goods = store.list_scanned_goods(user_key)
        st.session_state.pop("history_error", None)
    except ProfileStoreError as exc:
        saved_goods = []
        st.session_state["history_error"] = str(exc)
st.session_state["previous_goods_by_id"] = {item.good_id: item for item in saved_goods}

if st.session_state.get("active_user_key") != user_key:
    st.session_state.active_user_key = user_key
    for key in (
        "previous_good",
        "product_name_input",
        "product_code_input",
        "ingredients_input",
        "contains_input",
        "may_contain_input",
        "label_language",
        "label_review_confirmed",
        "scan_uncertain_fields",
        "active_label_source",
        "scan_status",
        "save_goods_consent",
        "confirm_remove_previous_good",
        "profile_delete_notice",
        "history_notice",
        "pending_allergen_additions",
        "profile_update_notice",
    ):
        st.session_state.pop(key, None)
    st.session_state.profile_widget = (
        [item.value for item in stored_profile.allergens.selected_allergens]
        if stored_profile
        else []
    )
    # A language picked before signing in wins over the saved one.
    chosen_language = st.session_state.pop("_language_chosen", False)
    if (
        stored_profile
        and not chosen_language
        and stored_profile.preferred_language in LANGUAGE_NAMES
    ):
        st.session_state["_language"] = stored_profile.preferred_language
    st.session_state.profile_language = _language()
    st.session_state.profile_consent = stored_profile is not None
    st.session_state.pop("label_data", None)
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": "Choose your allergens and add a label, then ask me to check it.",
        }
    ]

scan_widget_suffix = hashlib.sha256(user_key.encode()).hexdigest()[:12]
scan_digest_key = f"last_scanned_image_digest_{scan_widget_suffix}"
st.markdown(
    """<style>
    .block-container {max-width: 1120px; padding-top: 2rem; padding-bottom: 2rem;}
    [data-testid="stSidebar"] {border-right: 1px solid rgba(128,128,128,.18);}
    [data-testid="stSidebar"] [data-testid="stImage"] img {border-radius: 0;}
    </style>""",
    unsafe_allow_html=True,
)

if "messages" not in st.session_state:
    st.session_state.messages = [
        {
            "role": "assistant",
            "content": (
                "Hi, I’m SafeBite. Choose your allergens and add a label in the sidebar, "
                "then ask me to check it. I’ll show the checker’s result and supporting text here."
            ),
        }
    ]

with st.sidebar:
    st.image(str(_WORDMARK_PATH), width=190)
    st.caption(f"{t('Food-label screening')} · {user_email} · {t(auth_method)}")
    signout_label = "Exit guest session" if auth_method == "guest" else "Sign out"
    if st.button(t(signout_label), use_container_width=True):
        current_language = _language()
        st.session_state.clear()
        st.session_state["_language"] = current_language
        if auth_method == "google":
            st.logout()
            st.stop()
        else:
            st.rerun()

    st.subheader(t("Your profile"))
    selected_allergens = st.multiselect(
        t("Select the allergens you want to check"),
        options=list(_ALLERGENS_BY_ID),
        format_func=_allergen_label,
        key="profile_widget",
        placeholder=t("Choose one or more"),
    )
    st.selectbox(
        t("Preferred language"),
        options=list(LANGUAGE_NAMES),
        format_func=lambda code: LANGUAGE_NAMES[code],
        key="profile_language",
        on_change=_change_language,
        args=("profile_language",),
    )
    if auth_method == "guest":
        st.caption(
            t(
                "Guest mode: your allergy selections and label stay in this session only. "
                "They are not saved to an account or MongoDB."
            )
        )
    else:
        st.checkbox(
            t("I agree to save my allergy selections to my account for future sessions."),
            key="profile_consent",
            help=t(
                "Allergy information is sensitive health data. Save only if you want this feature."
            ),
        )
        if st.button(t("Save profile"), type="primary", use_container_width=True):
            if not st.session_state.profile_consent:
                st.warning(t("Agree to profile storage before saving."))
            elif not selected_allergens:
                st.warning(t("Choose at least one allergen before saving."))
            else:
                try:
                    assert store is not None
                    store.save(
                        user_key,
                        AllergenProfile(selected_allergens=selected_allergens),
                        st.session_state.profile_language,
                    )
                    st.success(t("Allergy profile saved to your account."))
                except ProfileStoreError as exc:
                    st.error(t(str(exc)))

        with st.expander(t("Delete saved profile")):
            st.caption(
                t("This permanently removes your saved allergy selections from the database.")
            )
            confirm_delete = st.checkbox(
                t("I understand this cannot be undone."), key="confirm_delete_profile"
            )
            st.button(
                t("Delete my saved profile"),
                key="delete_profile",
                disabled=not confirm_delete,
                on_click=_delete_saved_profile,
            )
        if notice := st.session_state.pop("profile_delete_notice", None):
            level, message = notice
            if level == "error":
                st.error(t(message))
            else:
                st.success(t(message))

    st.divider()
    st.subheader(t("Scan a product"))
    st.caption(
        t(
            "Capture the ingredient panel or upload a clear label photo. "
            "Check the extracted text before saving it."
        )
    )
    scan_mode = st.radio(
        t("Image source"),
        options=["Upload photo", "Use camera"],
        format_func=t,
        horizontal=True,
        label_visibility="collapsed",
        key=f"scan_input_mode_{scan_widget_suffix}",
    )
    if scan_mode == "Upload photo":
        image_file = st.file_uploader(
            t("Upload label image"),
            type=["jpg", "jpeg", "png"],
            key=f"scan_image_upload_{scan_widget_suffix}",
            max_upload_size=10,
        )
    else:
        image_file = st.camera_input(
            t("Take label photo"), key=f"scan_camera_image_{scan_widget_suffix}"
        )
    if image_file is not None:
        image_bytes = image_file.getvalue()
        image_digest = hashlib.sha256(image_bytes).hexdigest()
        if st.session_state.get(scan_digest_key) != image_digest:
            for key in (
                "product_name_input",
                "product_code_input",
                "ingredients_input",
                "contains_input",
                "may_contain_input",
            ):
                st.session_state[key] = ""
            st.session_state["label_language"] = "unknown"
            st.session_state["scan_uncertain_fields"] = []
            st.session_state["label_review_confirmed"] = False
            st.session_state.pop("scan_status", None)
            st.session_state.pop("label_data", None)
            st.session_state.pop("label_error", None)
            with st.spinner(t("Reading the label…")):
                try:
                    scan = extract_label_from_image(image_bytes)
                    st.session_state["product_name_input"] = scan.product_name
                    st.session_state["product_code_input"] = scan.product_code
                    ingredients_en = scan.ingredients_text_en.strip()
                    ingredients_pt = scan.ingredients_text_pt.strip()
                    if ingredients_en:
                        preferred_language = "en"
                    elif ingredients_pt:
                        preferred_language = "pt"
                    else:
                        preferred_language = "unsupported"
                    st.session_state["ingredients_input"] = ingredients_en or ingredients_pt
                    st.session_state["contains_input"] = (
                        scan.contains_text_en.strip() or scan.contains_text_pt.strip()
                    )
                    st.session_state["may_contain_input"] = (
                        scan.may_contain_text_en.strip() or scan.may_contain_text_pt.strip()
                    )
                    st.session_state["label_language"] = preferred_language
                    field_names = {
                        "ingredients": "ingredients_text",
                        "ingredients_text": "ingredients_text",
                        "ingredients_text_en": "ingredients_text",
                        "ingredients_text_pt": "ingredients_text",
                        "contains": "contains_text",
                        "contains_text": "contains_text",
                        "contains_text_en": "contains_text",
                        "contains_text_pt": "contains_text",
                        "may contain": "may_contain_text",
                        "may_contain": "may_contain_text",
                        "may_contain_text": "may_contain_text",
                        "may_contain_text_en": "may_contain_text",
                        "may_contain_text_pt": "may_contain_text",
                    }
                    uncertain = [
                        field_names[item.casefold()]
                        for item in scan.uncertain_fields
                        if item.casefold() in field_names
                    ]
                    st.session_state["scan_uncertain_fields"] = list(dict.fromkeys(uncertain))
                    st.session_state["label_review_confirmed"] = False
                    st.session_state["active_label_source"] = "photo scan"
                    st.session_state[scan_digest_key] = image_digest
                    st.session_state.pop("label_data", None)
                    st.session_state["scan_status"] = (
                        "English text was selected when available; Portuguese is used when no English "
                        "version was found. Review the fields below carefully."
                        if preferred_language in {"en", "pt"}
                        else "No English or Portuguese ingredient list was found. SafeBite cannot assess "
                        "this image; enter a supported version manually."
                    )
                except ProductScanError as exc:
                    st.error(t(str(exc)))
        if st.session_state.get("scan_status"):
            st.info(t(st.session_state.scan_status))

    st.subheader(t("Label details"))
    st.caption(t("Review the recognized text, or enter it manually, before saving the label."))
    with st.form("label_form"):
        st.text_input(t("Product name"), key="product_name_input", placeholder=t("Optional"))
        st.text_input(
            t("Printed product code (optional)"),
            key="product_code_input",
            placeholder=t("e.g. G-03535"),
        )
        st.selectbox(
            t("Label language"),
            options=["en", "pt", "unknown", "unsupported"],
            format_func=lambda code: t(
                {
                    "en": "English",
                    "pt": "Portuguese",
                    "unknown": "Unknown",
                    "unsupported": "Other language",
                }[code]
            ),
            key="label_language",
        )
        st.text_area(
            t("Ingredients"),
            key="ingredients_input",
            height=130,
            placeholder=t("e.g. wheat flour, milk powder, salt"),
        )
        with st.expander(t("Contains / may contain statements")):
            st.text_input(t("Contains"), key="contains_input", placeholder=t("e.g. milk"))
            st.text_input(t("May contain"), key="may_contain_input", placeholder=t("e.g. peanuts"))
        st.checkbox(
            t("I reviewed the full package label and checked this text."),
            key="label_review_confirmed",
        )
        st.form_submit_button(t("Save reviewed label"), type="primary", on_click=_save_label)

    if st.session_state.get("scan_uncertain_fields"):
        st.caption(t("The scan flagged text that may be unclear. Correct it above before saving."))
    if st.session_state.get("label_error"):
        st.warning(t(st.session_state.label_error))
    elif st.session_state.get("label_data"):
        st.success(t("Reviewed label saved for this session."))
        if auth_method != "guest":
            st.checkbox(
                t("I agree to save this product and reviewed label text to my account."),
                key="save_goods_consent",
                help=t(
                    "The uploaded image is not saved. Only the product details and reviewed label text are stored."
                ),
            )
        else:
            st.caption(t("Guest scan history is kept only for this session."))
        if st.button(
            t("Save to previously scanned goods"),
            key="save_scanned_good",
            use_container_width=True,
        ):
            if auth_method != "guest" and not st.session_state.get("save_goods_consent"):
                st.warning(t("Check the consent box before saving product history."))
            else:
                extraction = LabelExtraction.model_validate(st.session_state.label_data)
                product_name = st.session_state.get("product_name_input", "").strip()
                product_code = st.session_state.get("product_code_input", "").strip()
                source = st.session_state.get("active_label_source", "manual entry")
                try:
                    if auth_method == "guest":
                        good_id = uuid4().hex
                        record = StoredGood(
                            good_id=good_id,
                            name=product_name or "Scanned product",
                            product_code=product_code,
                            ingredients_text=extraction.ingredients_text or "",
                            contains_text=extraction.contains_text or "",
                            may_contain_text=extraction.may_contain_text or "",
                            language=extraction.language,
                            source=source,
                            saved_at=datetime.now(UTC),
                        )
                        st.session_state.guest_scanned_goods = [
                            item
                            for item in st.session_state.guest_scanned_goods
                            if not product_code or item.product_code != product_code
                        ] + [record]
                    else:
                        assert store is not None
                        store.save_scanned_good(
                            user_key,
                            name=product_name,
                            product_code=product_code,
                            ingredients_text=extraction.ingredients_text or "",
                            contains_text=extraction.contains_text or "",
                            may_contain_text=extraction.may_contain_text or "",
                            language=extraction.language,
                            source=source,
                        )
                    st.success(t("Product saved to your scan history."))
                    st.rerun()
                except ProfileStoreError as exc:
                    st.error(t(str(exc)))

    st.divider()
    st.caption(
        t(
            "Label photos are sent to the configured Google model for text extraction and are not stored. "
            "Product history is saved only after you opt in and save it."
        )
    )
    st.button(t("Clear session"), on_click=_clear_session, use_container_width=True)

    st.divider()
    if st.session_state.get("history_error"):
        st.warning(t(st.session_state.history_error))
    if history_notice := st.session_state.pop("history_notice", None):
        st.success(t(history_notice))
    if saved_goods:
        st.selectbox(
            t("Previously scanned goods"),
            options=[""] + [good.good_id for good in saved_goods],
            format_func=lambda good_id: (
                t("Choose a saved product…")
                if not good_id
                else next(
                    (
                        f"{t(good.name)} · {good.product_code}"
                        if good.product_code
                        else t(good.name)
                        for good in saved_goods
                        if good.good_id == good_id
                    ),
                    t("Saved product"),
                )
            ),
            key="previous_good",
            on_change=_restore_scanned_good,
        )
        confirm_remove_good = st.checkbox(
            t("Confirm removal of the selected scan."), key="confirm_remove_previous_good"
        )
        st.button(
            t("Remove selected saved good"),
            key="remove_previous_good",
            use_container_width=True,
            disabled=not confirm_remove_good or not st.session_state.get("previous_good"),
            on_click=_delete_previous_good,
        )
    else:
        st.caption(t("Previously scanned goods will appear here when saved."))

st.title(t("Check a food label"))
st.write(
    t(
        "Ask a question about the label you saved. The assessment comes from the deterministic checker."
    )
)

profile_ready = bool(selected_allergens)
label_data = st.session_state.get("label_data")
label_ready = bool(label_data)

profile_col, label_col = st.columns(2)
with profile_col, st.container(border=True):
    st.markdown(f"**{t('Active profile')}**")
    st.write(
        ", ".join(_allergen_name(item) for item in selected_allergens)
        if profile_ready
        else t("No allergens selected yet.")
    )
with label_col, st.container(border=True):
    st.markdown(f"**{t('Current label')}**")
    if label_ready:
        saved_label = LabelExtraction.model_validate(label_data)
        st.write(
            t(
                "Saved · {label_language} · ingredient text ready",
                label_language=saved_label.language.upper(),
            )
        )
    else:
        st.write(t("No label saved yet."))

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(_message_text(message))
        _show_assessment(message.get("assessment"))

prompt = st.chat_input(t("Ask SafeBite to check this label"))

if prompt:
    st.session_state.messages.append({"role": "user", "content": prompt})
    with st.chat_message("user"):
        st.markdown(prompt)

    assessment_data: dict[str, Any] | None = None
    active_allergens = [AllergenId(value) for value in selected_allergens]
    proposed_additions = explicit_allergy_additions(prompt, active_allergens)
    if proposed_additions:
        st.session_state["pending_allergen_additions"] = [item.value for item in proposed_additions]
        response = (
            "I noticed you mentioned an allergy to {names}. Would you like me to add "
            "that to your active allergy profile? I’ll wait for your confirmation."
        )
    elif quick_reply := basic_reply(prompt):
        response = quick_reply
    elif not profile_ready or not label_ready:
        response = (
            "Choose at least one allergen and save the complete label text in the sidebar first."
        )
    else:
        active_profile = AllergenProfile(selected_allergens=selected_allergens)
        active_label = LabelExtraction.model_validate(label_data)
        with st.spinner(t("Checking the label…")):
            turn = ask(prompt, active_profile, active_label, language=_language())
        response = turn.answer
        if turn.assessment is not None:
            assessment_data = turn.assessment.model_dump(mode="json")

    reply = {
        "role": "assistant",
        "content": response,
        "assessment": assessment_data,
        "allergens": [item.value for item in proposed_additions],
    }
    st.session_state.messages.append(reply)
    with st.chat_message("assistant"):
        st.markdown(_message_text(reply))
        _show_assessment(assessment_data)

if st.session_state.get("profile_update_notice"):
    st.info(t(st.session_state.pop("profile_update_notice")))

pending_additions = st.session_state.get("pending_allergen_additions", [])
if pending_additions:
    pending_names = ", ".join(_allergen_name(AllergenId(value)) for value in pending_additions)
    with st.container(border=True):
        st.markdown(f"**{t('Add {names} to your allergy profile?', names=pending_names)}**")
        st.caption(
            t(
                "SafeBite only changes your profile after you confirm here. "
                "Your account is updated only if you already opted in to profile storage."
            )
        )
        confirm_col, decline_col = st.columns(2)
        with confirm_col:
            st.button(
                t("Add to profile"),
                key="confirm_profile_additions",
                type="primary",
                on_click=_confirm_allergen_additions,
            )
        with decline_col:
            st.button(
                t("Keep unchanged"),
                key="decline_profile_additions",
                on_click=_decline_allergen_additions,
            )
