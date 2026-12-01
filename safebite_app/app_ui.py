"""Authenticated SafeBite screens: account menu, profiles, history, and label chat."""

from __future__ import annotations

from datetime import UTC, datetime
from html import escape
from pathlib import Path
from typing import Any
from uuid import uuid4

import streamlit as st

from safebite_agent.agent import ask, basic_reply
from safebite_agent.allergen_reference import EU_ALLERGEN_CATALOG
from safebite_agent.profile_intake import explicit_allergy_additions
from safebite_agent.profile_store import (
    MongoProfileStore,
    ProfileStoreError,
    StoredAllergyProfile,
    StoredGood,
)
from safebite_agent.product_scanner import ProductScanError, extract_label_from_image
from safebite_agent.schemas import AllergenId, AllergenProfile, LabelExtraction, RiskAssessment

ALLERGENS = {item.allergen_id: item for item in EU_ALLERGEN_CATALOG.allergens}
_WORDMARK_PATH = Path(__file__).resolve().parent.parent / "assets" / "safebite-wordmark.png"


@st.cache_resource(show_spinner=False)
def _profile_store() -> MongoProfileStore:
    from safebite_agent.config import MONGODB_DATABASE, MONGODB_URI

    store = MongoProfileStore(MONGODB_URI, MONGODB_DATABASE)
    store.ping()
    return store


def _open_camera_capture() -> None:
    st.session_state["camera_capture_generation"] = st.session_state.get("camera_capture_generation", 0) + 1
    st.session_state["camera_capture_open"] = True


def _capture_camera_photo(widget_key: str) -> None:
    image = st.session_state.get(widget_key)
    if image is not None:
        st.session_state["pending_scan_image_bytes"] = image.getvalue()
    st.session_state["camera_capture_open"] = False


def _scan_image_bytes(image_bytes: bytes) -> None:
    try:
        scan = extract_label_from_image(image_bytes)
        en, pt = scan.ingredients_text_en.strip(), scan.ingredients_text_pt.strip()
        st.session_state["product_name_input"] = scan.product_name
        st.session_state["product_code_input"] = scan.product_code
        st.session_state["ingredients_input"] = en or pt
        st.session_state["contains_input"] = scan.contains_text_en.strip() or scan.contains_text_pt.strip()
        st.session_state["may_contain_input"] = scan.may_contain_text_en.strip() or scan.may_contain_text_pt.strip()
        st.session_state["label_language"] = "en" if en else ("pt" if pt else "unsupported")
        st.session_state["label_review_confirmed"] = False
        st.session_state["scan_uncertain_fields"] = scan.uncertain_fields
        st.session_state["active_label_source"] = "photo scan"
        st.session_state["scan_status"] = "English was selected when available; Portuguese is used only when English was not found. Review the extracted text."
        st.session_state.pop("label_data", None)
    except ProductScanError as exc:
        st.session_state["scan_status"] = str(exc)


def render_app(user_key: str, user_email: str, auth_method: str) -> None:
    store: MongoProfileStore | None = None
    try:
        if auth_method == "guest":
            profiles = list(st.session_state.get("guest_profiles", []))
            goods = list(st.session_state.get("guest_scanned_goods", []))
            saved_active_id = None
        else:
            store = _profile_store()
            profiles = store.list_profiles(user_key)
            goods = store.list_scanned_goods(user_key)
            saved_active_id = store.active_profile_id(user_key)
    except ProfileStoreError as exc:
        st.error(str(exc))
        st.info("Check docs/LOGIN_AND_MONGODB.md for login and database setup.")
        st.stop()

    if st.session_state.get("active_user_key") != user_key:
        for key in (
            "active_profile_id", "label_data", "product_name_input", "product_code_input",
            "ingredients_input", "contains_input", "may_contain_input", "label_language",
            "label_review_confirmed", "scan_uncertain_fields", "scan_status",
            "active_label_source", "pending_allergen_additions", "messages",
        ):
            st.session_state.pop(key, None)
    st.session_state["active_auth_method"] = auth_method
    st.session_state["active_user_key"] = user_key
    st.session_state["_profiles_cache"] = profiles
    st.session_state["previous_goods_by_id"] = {item.good_id: item for item in goods}
    profile_ids = {item.profile_id for item in profiles}
    active_id = st.session_state.get("active_profile_id") or saved_active_id
    if active_id not in profile_ids:
        active_id = profiles[0].profile_id if profiles else None
    st.session_state["active_profile_id"] = active_id
    active = next((item for item in profiles if item.profile_id == active_id), None)
    selected = list(active.allergens.selected_allergens) if active else []
    pending_scan = st.session_state.pop("pending_scan_image_bytes", None)
    if pending_scan:
        _scan_image_bytes(pending_scan)
    pending_chat_text = st.session_state.pop("pending_chat_text", None)

    st.markdown("""<style>
    .block-container {max-width:1120px;padding-top:5.25rem;padding-bottom:2rem;}
    [data-testid="stSidebar"] {border-right:1px solid color-mix(in srgb,var(--text-color,#888) 14%,transparent);}
    [data-testid="stSidebar"] [data-testid="stVerticalBlockBorderWrapper"] {border-radius:12px;}
    .st-key-account_menu_toggle {position:fixed!important;top:4.1rem;right:1.25rem;z-index:10001;}
    .st-key-account_menu_toggle button {
        width:56px;height:56px;min-width:56px;padding:0;border-radius:50%;
        background:var(--secondary-background-color,rgba(128,145,165,.14));
        border:1px solid color-mix(in srgb,var(--text-color,#eef3f8) 18%,transparent);
        color:var(--text-color,#eef3f8);justify-content:center;box-shadow:0 3px 12px rgba(0,0,0,.14);
    }
    .st-key-account_menu_toggle button:hover {border-color:color-mix(in srgb,var(--text-color,#eef3f8) 35%,transparent);background:var(--secondary-background-color,rgba(128,145,165,.14));}
    .st-key-account_menu_toggle [data-testid="stIconMaterial"] {font-size:24px!important;}
    .st-key-account_menu_panel {
        position:fixed!important;top:8.1rem;right:1.25rem;z-index:10000;width:320px;
        background:var(--secondary-background-color,#17212b);color:var(--text-color,#eef3f8);
        border:1px solid color-mix(in srgb,var(--text-color,#eef3f8) 16%,transparent);
        border-radius:18px;box-shadow:0 20px 55px rgba(0,0,0,.38);padding:.6rem .7rem;
    }
    .st-key-account_menu_panel [data-testid="stMarkdownContainer"] p {margin:.15rem 0;}
    .st-key-account_menu_panel div.stButton > button {
        min-height:2.7rem;text-align:left;justify-content:flex-start;border:0;
        border-radius:9px;background:transparent;color:var(--text-color,#eef3f8);padding:.55rem .75rem;
    }
    .st-key-account_menu_panel div.stButton > button:hover {background:color-mix(in srgb,var(--text-color,#eef3f8) 9%,transparent);border:0;}
    .account-menu-user {display:flex;align-items:center;gap:.8rem;padding:.65rem .45rem .9rem;}
    .account-menu-avatar {height:44px;width:44px;flex:0 0 44px;border-radius:50%;display:flex;
        align-items:center;justify-content:center;background:color-mix(in srgb,var(--text-color,#f5f8fb) 10%,var(--secondary-background-color,#273c4a));
        color:var(--text-color,#f5f8fb);font-weight:700;font-size:1.1rem;}
    .account-menu-email {font-weight:650;overflow-wrap:anywhere;}
    .account-menu-count {font-size:.83rem;opacity:.72;margin-top:.15rem;}
    .account-menu-divider {height:1px;background:rgba(150,165,180,.2);margin:.35rem 0 .55rem;}
    .st-key-camera_capture_button {position:fixed!important;z-index:10002;
        left:calc(17rem + 8.4rem);bottom:4.1rem;}
    .st-key-camera_capture_button button {width:40px;height:40px;min-width:40px;padding:0;
        border-radius:50%;background:transparent;border:0;color:var(--text-color,#f4f4f4);
        justify-content:center;box-shadow:none;}
    .st-key-camera_capture_button button:hover {background:color-mix(in srgb,var(--text-color,#fff) 8%,transparent);border:0;}
    .st-key-camera_capture_button [data-testid="stIconMaterial"] {font-size:19px!important;}
    [data-testid="stChatInputTextArea"] {padding-left:3.5rem!important;}
    .st-key-camera_capture_panel {position:fixed!important;z-index:10003;left:calc(var(--sidebar-width,17rem) + 8rem);
        bottom:8rem;width:min(400px,calc(100vw - 2rem));background:var(--secondary-background-color,#222);
        border:1px solid color-mix(in srgb,var(--text-color,#fff) 18%,transparent);border-radius:16px;
        box-shadow:0 16px 45px rgba(0,0,0,.4);padding:1rem;}
    @media(max-width:900px) {
        .st-key-camera_capture_button {left:4.2rem;}
        .st-key-camera_capture_panel {left:1rem;}
    }
    [class*="st-key-delete_history"] button {background:#c83e4d;color:white;border-color:#c83e4d;}
    </style>""", unsafe_allow_html=True)
    if st.button("", icon=":material/account_circle:", help="Account and profiles", key="account_menu_toggle"):
        st.session_state["account_menu_open"] = not st.session_state.get("account_menu_open", False)
        st.rerun()
    if st.session_state.get("account_menu_open"):
        with st.container(key="account_menu_panel"):
            initial = escape((user_email[:1] or "G").upper())
            st.markdown(
                f'<div class="account-menu-user"><div class="account-menu-avatar">{initial}</div>'
                f'<div><div class="account-menu-email">{escape(user_email)}</div>'
                f'<div class="account-menu-count">{len(profiles)} profile{"s" if len(profiles) != 1 else ""}</div></div></div>'
                '<div class="account-menu-divider"></div>',
                unsafe_allow_html=True,
            )
            for label, view_key in (("◉  Profile overview", "profile"), ("⚙  Manage profiles", "manage_profiles"), ("◷  Scanning history", "history"), ("⌂  Label checker", "home")):
                if st.button(label, key=f"account_{view_key}", use_container_width=True, type="tertiary"):
                    st.session_state["app_view"] = view_key
                    st.session_state["account_menu_open"] = False
                    st.rerun()
            signout = "Exit guest session" if auth_method == "guest" else "Sign out"
            st.markdown('<div class="account-menu-divider"></div>', unsafe_allow_html=True)
            if st.button(f"↪  {signout}", key="account_signout", use_container_width=True, type="tertiary"):
                st.session_state.clear()
                if auth_method == "google":
                    st.logout()
                    st.stop()
                st.rerun()

    def persist(updated: list[StoredAllergyProfile], new_active: str | None) -> None:
        if auth_method == "guest":
            st.session_state["guest_profiles"] = updated
        else:
            assert store is not None
            store.save_profiles(user_key, updated, new_active)
        st.session_state["_profiles_cache"] = updated
        st.session_state["active_profile_id"] = new_active

    view = st.session_state.get("app_view", "home")
    if view == "profile":
        st.title("Your profile")
        st.caption(user_email)
        st.metric("Profiles", len(profiles))
        st.write(f"Active profile: **{active.name if active else 'None'}**")
        st.write(f"Saved scans: **{len(goods)}**")
        if st.button("Manage profiles", type="primary"):
            st.session_state["app_view"] = "manage_profiles"
            st.rerun()
        return

    if view == "manage_profiles":
        st.title("Manage profiles")
        st.caption("Create and maintain a separate allergy profile for each person.")
        for profile in profiles:
            with st.container(border=True):
                st.markdown(f"**{profile.name}**" + (" · Active" if profile.profile_id == active_id else ""))
                with st.form(f"profile_edit_{profile.profile_id}"):
                    name = st.text_input("Profile name", value=profile.name, key=f"profile_name_{profile.profile_id}")
                    allergens = st.multiselect(
                        "Allergens", options=list(ALLERGENS), default=list(profile.allergens.selected_allergens),
                        format_func=lambda key: f"{ALLERGENS[key].name_en} / {ALLERGENS[key].name_pt}",
                        key=f"profile_allergens_{profile.profile_id}",
                    )
                    language = st.selectbox("Preferred language", ["en", "pt"], index=["en", "pt"].index(profile.preferred_language), format_func=lambda code: "English" if code == "en" else "Português", key=f"profile_language_{profile.profile_id}")
                    save = st.form_submit_button("Save changes")
                col_active, col_delete = st.columns(2)
                with col_active:
                    if st.button("Use this profile", key=f"use_profile_{profile.profile_id}", disabled=active_id == profile.profile_id):
                        persist(profiles, profile.profile_id)
                        st.session_state["app_view"] = "home"
                        st.rerun()
                with col_delete:
                    if st.button("Delete profile", key=f"ask_delete_profile_{profile.profile_id}"):
                        st.session_state["pending_profile_delete"] = profile.profile_id
                if save:
                    clean_name = name.strip()
                    if not clean_name or not allergens:
                        st.error("Enter a profile name and choose at least one allergen.")
                    elif any(p.profile_id != profile.profile_id and p.name.casefold() == clean_name.casefold() for p in profiles):
                        st.error("Profile names must be unique.")
                    else:
                        replacement = StoredAllergyProfile(profile.profile_id, clean_name, AllergenProfile(selected_allergens=allergens), language)
                        persist([replacement if p.profile_id == profile.profile_id else p for p in profiles], active_id)
                        st.rerun()
                if st.session_state.get("pending_profile_delete") == profile.profile_id:
                    st.warning(f"Are you sure you want to delete **{profile.name}**?")
                    yes, no = st.columns(2)
                    with yes:
                        if st.button("Yes, delete", key=f"yes_delete_profile_{profile.profile_id}", type="primary"):
                            remaining = [p for p in profiles if p.profile_id != profile.profile_id]
                            next_active = active_id if active_id != profile.profile_id else (remaining[0].profile_id if remaining else None)
                            persist(remaining, next_active)
                            st.session_state.pop("active_profile_picker", None)
                            st.session_state.pop("pending_profile_delete", None)
                            st.rerun()
                    with no:
                        if st.button("No, keep it", key=f"no_delete_profile_{profile.profile_id}"):
                            st.session_state.pop("pending_profile_delete", None)
                            st.rerun()

        st.subheader("Create a profile")
        with st.form("new_profile_form"):
            name = st.text_input("Name", placeholder="e.g. My profile")
            allergens = st.multiselect("Allergens", options=list(ALLERGENS), format_func=lambda key: f"{ALLERGENS[key].name_en} / {ALLERGENS[key].name_pt}", key="new_profile_allergens")
            language = st.selectbox("Preferred language", ["en", "pt"], format_func=lambda code: "English" if code == "en" else "Português", key="new_profile_language")
            create = st.form_submit_button("Create profile")
        if create:
            if not name.strip() or not allergens:
                st.error("Enter a name and choose at least one allergen.")
            elif any(p.name.casefold() == name.strip().casefold() for p in profiles):
                st.error("Profile names must be unique.")
            else:
                st.session_state["pending_profile_create"] = {"name": name.strip(), "allergens": [a.value for a in allergens], "language": language}
        draft = st.session_state.get("pending_profile_create")
        if draft:
            destination = "in this guest session" if auth_method == "guest" else "in our database"
            st.warning(f"Are you sure you want to store it {destination}?")
            yes, no = st.columns(2)
            with yes:
                if st.button("Yes, save profile", type="primary", key="yes_create_profile"):
                    new_profile = StoredAllergyProfile(uuid4().hex, draft["name"], AllergenProfile(selected_allergens=[AllergenId(v) for v in draft["allergens"]]), draft["language"])
                    persist([*profiles, new_profile], new_profile.profile_id)
                    st.session_state.pop("pending_profile_create", None)
                    st.rerun()
            with no:
                if st.button("No, cancel", key="no_create_profile"):
                    st.session_state.pop("pending_profile_create", None)
                    st.rerun()
        return

    if view == "history":
        st.title("Scanning history")
        st.caption("Saved label text only. Uploaded photos are never saved to history.")
        for good in goods:
            with st.container(border=True):
                st.markdown(f"**{good.name}**" + (f" · `{good.product_code}`" if good.product_code else ""))
                st.caption(f"{good.language.upper()} · {good.saved_at.strftime('%Y-%m-%d %H:%M UTC')}")
                st.write(good.ingredients_text[:240] + ("…" if len(good.ingredients_text) > 240 else ""))
                with st.expander("Show full label"):
                    st.write(good.ingredients_text)
                    if good.contains_text: st.write("Contains:", good.contains_text)
                    if good.may_contain_text: st.write("May contain:", good.may_contain_text)
                if st.button("Use this label", key=f"use_history_{good.good_id}"):
                    st.session_state["product_name_input"] = good.name
                    st.session_state["product_code_input"] = good.product_code
                    st.session_state["ingredients_input"] = good.ingredients_text
                    st.session_state["contains_input"] = good.contains_text
                    st.session_state["may_contain_input"] = good.may_contain_text
                    st.session_state["label_language"] = good.language
                    st.session_state["label_review_confirmed"] = False
                    st.session_state["active_label_source"] = "previous scan"
                    st.session_state["label_data"] = LabelExtraction(
                        language=good.language,
                        ingredients_text=good.ingredients_text or None,
                        contains_text=good.contains_text or None,
                        may_contain_text=good.may_contain_text or None,
                        uncertain_fields=[], is_complete=True, human_reviewed=True,
                    ).model_dump(mode="json")
                    st.session_state["app_view"] = "home"
                    st.rerun()
                if st.button("Delete", key=f"delete_history_{good.good_id}"):
                    st.session_state["pending_history_delete"] = good.good_id
                if st.session_state.get("pending_history_delete") == good.good_id:
                    st.warning(f"Are you sure you want to delete **{good.name}**?")
                    yes, no = st.columns(2)
                    with yes:
                        if st.button("Yes, delete", key=f"yes_history_{good.good_id}", type="primary"):
                            if auth_method == "guest":
                                st.session_state["guest_scanned_goods"] = [g for g in goods if g.good_id != good.good_id]
                            else:
                                assert store is not None
                                store.delete_scanned_good(user_key, good.good_id)
                            st.session_state.pop("pending_history_delete", None)
                            st.rerun()
                    with no:
                        if st.button("No, keep it", key=f"no_history_{good.good_id}"):
                            st.session_state.pop("pending_history_delete", None)
                            st.rerun()
        if not goods: st.info("No saved scans yet.")
        return

    if not st.session_state.get("messages"):
        st.session_state["messages"] = [{"role": "assistant", "content": "Choose a profile and add a label, then ask me to check it."}]
    with st.sidebar:
        st.image(str(_WORDMARK_PATH), width=220)
        st.markdown("### Active profile")
        if profiles:
            picked = st.selectbox(
                "Choose a profile", [p.profile_id for p in profiles],
                index=[p.profile_id for p in profiles].index(active_id),
                format_func=lambda pid: next(p.name for p in profiles if p.profile_id == pid),
                key="active_profile_picker",
            )
            if picked != active_id:
                st.session_state["active_profile_id"] = picked
                if auth_method != "guest":
                    assert store is not None
                    store.save_profiles(user_key, profiles, picked)
                st.rerun()
            st.caption(", ".join(ALLERGENS[a].name_en for a in selected))
        else:
            st.info("No allergy profiles yet.")
            if st.button("Create a profile", key="sidebar_create_profile"):
                st.session_state["app_view"] = "manage_profiles"
                st.rerun()

        st.divider()
        with st.container(border=True):
            st.markdown("**Current label**")
            label = st.session_state.get("label_data")
            ingredients = (
                LabelExtraction.model_validate(label).ingredients_text or ""
                if label else st.session_state.get("ingredients_input", "").strip()
            )
            if ingredients:
                st.caption(f"{st.session_state.get('product_name_input') or 'Scanned product'} · " + ("saved" if label else "awaiting review"))
                st.write(ingredients[:210] + ("…" if len(ingredients) > 210 else ""))
                with st.expander("Show full label and edit"):
                    st.text_input("Product name", key="product_name_input")
                    st.text_input("Product code", key="product_code_input")
                    st.selectbox("Label language", ["en", "pt", "unknown", "unsupported"], key="label_language")
                    st.text_area("Ingredients", key="ingredients_input", height=140)
                    st.text_input("Contains", key="contains_input")
                    st.text_input("May contain", key="may_contain_input")
                    st.checkbox("I reviewed the full package label and checked this text.", key="label_review_confirmed")
                    if st.button("Save reviewed label", key="sidebar_save_label", type="primary"):
                        _save_current_label()
                        st.rerun()
                if label and st.button("Save to scanning history", key="sidebar_save_good"):
                    if not st.session_state.get("label_review_confirmed"):
                        st.warning("Review the label before saving it to history.")
                    else:
                        _store_good(auth_method, user_key, store, goods)
                        st.rerun()
            else:
                st.caption("No label saved yet. Upload one with the + button or capture it below.")
                if st.session_state.get("scan_status"):
                    st.info(st.session_state["scan_status"])
                with st.expander("Enter label manually"):
                    with st.form("manual_label_form"):
                        st.text_input("Product name", key="product_name_input")
                        st.text_input("Product code", key="product_code_input")
                        st.selectbox("Label language", ["en", "pt", "unknown", "unsupported"], key="label_language")
                        st.text_area("Ingredients", key="ingredients_input", height=130)
                        st.text_input("Contains", key="contains_input")
                        st.text_input("May contain", key="may_contain_input")
                        st.checkbox("I reviewed the full package label and checked this text.", key="label_review_confirmed")
                        if st.form_submit_button("Save reviewed label", type="primary"):
                            _save_current_label()
                            st.rerun()
        if st.session_state.get("scan_uncertain_fields"):
            st.warning("Some extracted text may be unclear. Review and correct it before use.")

    st.title("Check a food label")

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            _show_assessment(message.get("assessment"))
    st.button("", icon=":material/photo_camera:", help="Take a label photo", key="camera_capture_button", on_click=_open_camera_capture)
    if st.session_state.get("camera_capture_open"):
        generation = st.session_state.get("camera_capture_generation", 1)
        camera_key = f"composer_camera_{generation}"
        with st.container(key="camera_capture_panel"):
            st.markdown("**Take a label photo**")
            st.camera_input("Capture the ingredient panel", key=camera_key, on_change=_capture_camera_photo, args=(camera_key,))
            if st.button("Cancel", key=f"cancel_camera_{generation}"):
                st.session_state["camera_capture_open"] = False
                st.rerun()
    submission = st.chat_input(
        "Ask SafeBite to check this label",
        key="safe_chat_input",
        accept_file=True,
        file_type=["jpg", "jpeg", "png"],
        max_upload_size=3,
    )
    prompt = pending_chat_text
    if submission is not None:
        if hasattr(submission, "files"):
            attached_files = submission.files
            prompt = submission.text.strip() or pending_chat_text
            if attached_files:
                st.session_state["pending_scan_image_bytes"] = attached_files[0].getvalue()
                if prompt:
                    st.session_state["pending_chat_text"] = prompt
                st.rerun()
        else:
            prompt = str(submission).strip() or pending_chat_text
    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        pending = explicit_allergy_additions(prompt, selected)
        assessment_data = None
        if pending:
            st.session_state["pending_allergen_additions"] = [item.value for item in pending]
            response = "I noticed a new allergy. Would you like to add it to the active profile?"
        elif quick := basic_reply(prompt):
            response = quick
        elif not active or not st.session_state.get("label_data"):
            response = "Choose an allergy profile and save a label first, then I can check it."
        else:
            turn = ask(prompt, AllergenProfile(selected_allergens=selected), LabelExtraction.model_validate(st.session_state.label_data))
            response = turn.answer
            if turn.assessment: assessment_data = turn.assessment.model_dump(mode="json")
        st.session_state.messages.append({"role": "assistant", "content": response, "assessment": assessment_data})
        st.rerun()
    if st.session_state.get("pending_allergen_additions"):
        pending = [AllergenId(value) for value in st.session_state["pending_allergen_additions"]]
        st.warning("Add " + ", ".join(ALLERGENS[item].name_en for item in pending) + " to the active profile?")
        yes, no = st.columns(2)
        with yes:
            if st.button("Yes, add", type="primary", key="yes_add_allergens"):
                if active:
                    merged = list(dict.fromkeys([*selected, *pending]))
                    replacement = StoredAllergyProfile(active.profile_id, active.name, AllergenProfile(selected_allergens=merged), active.preferred_language)
                    persist([replacement if p.profile_id == active.profile_id else p for p in profiles], active.profile_id)
                st.session_state.pop("pending_allergen_additions", None)
                st.rerun()
        with no:
            if st.button("No, keep unchanged", key="no_add_allergens"):
                st.session_state.pop("pending_allergen_additions", None)
                st.rerun()


def _save_current_label() -> None:
    if not st.session_state.get("label_review_confirmed"):
        st.session_state["label_error"] = "Review and confirm the complete package label first."
        return
    ingredients = st.session_state.get("ingredients_input", "").strip()
    if not ingredients:
        st.session_state["label_error"] = "Enter the full ingredient list before saving."
        return
    label = LabelExtraction(
        language=st.session_state.get("label_language", "unknown"),
        ingredients_text=ingredients,
        contains_text=st.session_state.get("contains_input", "").strip() or None,
        may_contain_text=st.session_state.get("may_contain_input", "").strip() or None,
        uncertain_fields=[], is_complete=True, human_reviewed=True,
    )
    st.session_state["label_data"] = label.model_dump(mode="json")
    st.session_state.pop("label_error", None)


def _store_good(auth_method: str, user_key: str, store: MongoProfileStore | None, goods: list[StoredGood]) -> None:
    extraction = LabelExtraction.model_validate(st.session_state["label_data"])
    name = st.session_state.get("product_name_input", "").strip() or "Scanned product"
    code = st.session_state.get("product_code_input", "").strip()
    values = dict(name=name, product_code=code, ingredients_text=extraction.ingredients_text or "", contains_text=extraction.contains_text or "", may_contain_text=extraction.may_contain_text or "", language=extraction.language, source=st.session_state.get("active_label_source", "manual entry"))
    if auth_method == "guest":
        record = StoredGood(uuid4().hex, saved_at=datetime.now(UTC), **values)
        st.session_state["guest_scanned_goods"] = [*goods, record]
    else:
        assert store is not None
        store.save_scanned_good(user_key, **values)


def _show_assessment(data: dict[str, Any] | None) -> None:
    if data is None:
        return
    assessment = RiskAssessment.model_validate(data)
    if assessment.state == "risk_found": st.error("**Risk found**")
    elif assessment.state == "possible_risk": st.warning("**Possible risk**")
    elif assessment.state == "cannot_assess": st.info("**Cannot assess**")
    else: st.info("**No match found in readable text**")
    st.write(assessment.explanation)
    seen: set[AllergenId] = set()
    for evidence in assessment.evidence:
        if evidence.allergen_id in seen: continue
        seen.add(evidence.allergen_id)
        allergen = ALLERGENS[evidence.allergen_id]
        st.markdown(f"> {evidence.quote}")
        st.caption(f"{allergen.name_en} / {allergen.name_pt} · {evidence.evidence_type.replace('_', ' ')} · Annex II ({evidence.source_version})")
