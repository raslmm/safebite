"""Authenticated SafeBite screens: account menu, profiles, history, and label chat."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from html import escape
from typing import Any, cast
from uuid import uuid4

import streamlit as st

from safebite_agent.agent import ask, basic_reply
from safebite_agent.allergen_reference import EU_ALLERGEN_CATALOG
from safebite_agent.product_scanner import ProductScan
from safebite_agent.profile_intake import explicit_allergy_additions
from safebite_agent.profile_store import (
    MongoProfileStore,
    ProfileStoreError,
    StoredAllergyProfile,
    StoredBmi,
    StoredGood,
)
from safebite_agent.schemas import (
    AllergenId,
    AllergenProfile,
    AllergenReference,
    LabelExtraction,
    LabelLanguage,
    RiskAssessment,
)
from safebite_agent.tools import ProfileChangeRequest, ToolContext, apply_profile_change
from safebite_app.pt_version import (
    LANGUAGES,
    current_language,
    format_number,
    language_switch,
    t,
    t_error,
)
from safebite_app.styles import wordmark_html

ALLERGENS = {item.allergen_id: item for item in EU_ALLERGEN_CATALOG.allergens}


@st.cache_resource(show_spinner=False)
def _profile_store() -> MongoProfileStore:
    from safebite_agent.config import MONGODB_DATABASE, MONGODB_URI

    store = MongoProfileStore(MONGODB_URI, MONGODB_DATABASE)
    store.ping()
    return store


# Scrolls the page to the newest chat message. Fixed text with no user input in it; it runs via
# st.html(..., unsafe_allow_javascript=True) because Streamlit does not follow new messages itself.
_SCROLL_TO_BOTTOM = (
    '<div class="sb-autoscroll"></div><script>setTimeout(() => {'
    ' const main = document.querySelector(\'[data-testid="stMain"]\');'
    ' if (main) main.scrollTo({top: main.scrollHeight, behavior: "smooth"}); }, 150)</script>'
)


def _typing_dots() -> str:
    return (
        f'<div class="sb-typing" role="status" aria-label="{escape(t("SafeBite is checking"))}">'
        "<span></span><span></span><span></span></div>"
    )


def _allergen_name(allergen_id: AllergenId) -> str:
    allergen = ALLERGENS[allergen_id]
    return allergen.name_pt if current_language() == "pt" else allergen.name_en


def _product_name(name: str) -> str:
    """Return a product name for display; only the unnamed-product placeholder is translated."""
    return t(name) if name in ("", "Scanned product") else name


_NAV_ITEMS = (
    ("home", "Label checker", ":material/fact_check:"),
    ("health", "Health tools", ":material/monitor_heart:"),
    ("profile", "Profile overview", ":material/account_circle:"),
    ("manage_profiles", "Manage profiles", ":material/tune:"),
    ("history", "Scanning history", ":material/history:"),
)


def _camera_dialog() -> None:
    # Not a decorator: the title has to be translated on each call, not once at import.
    st.dialog(t("Scan a label"))(_camera_dialog_body)()


def _camera_dialog_body() -> None:
    st.caption(
        t(
            "Fill the frame with the ingredient list and hold steady so the text is sharp. "
            "The photo is sent to an AI model to read the label text and is not stored."
        )
    )
    generation = st.session_state.get("camera_generation", 0)
    photo = st.camera_input(
        t("Ingredient list"), key=f"camera_photo_{generation}", label_visibility="collapsed"
    )
    if photo is not None:
        st.session_state["pending_scan_image_bytes"] = photo.getvalue()
        st.rerun()


# Pages that belong to a menu item, so the menu highlights the right entry.
_NAV_SECTION = {"bmi": "health", "tdee": "health"}

# Health tools -------------------------------------------------------------------------------
# BMI bands are the WHO adult categories. TDEE uses the Mifflin-St Jeor BMR equation times a
# standard activity factor. Both are estimates for adults, not medical advice.
_BMI_BANDS = (
    (18.5, "Underweight", "warn"),
    (25.0, "Healthy weight", "ok"),
    (30.0, "Overweight", "warn"),
    (float("inf"), "Obesity", "risk"),
)
_ACTIVITY_LEVELS = {
    "Sedentary (little or no exercise)": 1.2,
    "Lightly active (1-3 days a week)": 1.375,
    "Moderately active (3-5 days a week)": 1.55,
    "Very active (6-7 days a week)": 1.725,
    "Extra active (hard daily exercise or physical job)": 1.9,
}


def bmi_value(height_cm: float, weight_kg: float) -> float:
    height_m = height_cm / 100
    return weight_kg / (height_m * height_m)


def bmi_category(bmi: float) -> tuple[str, str]:
    """Return (category name, tone) for an adult BMI."""
    for upper, name, tone in _BMI_BANDS:
        if bmi < upper:
            return name, tone
    return _BMI_BANDS[-1][1], _BMI_BANDS[-1][2]


def bmr_mifflin(sex: str, age: int, height_cm: float, weight_kg: float) -> float:
    base = 10 * weight_kg + 6.25 * height_cm - 5 * age
    return base + 5 if sex == "Male" else base - 161


def _stat_card(label: str, value: str, note: str, tone: str = "ok") -> None:
    st.html(
        f'<div class="sb-stat sb-stat--{tone}"><div class="sb-stat__label">{escape(label)}</div>'
        f'<div class="sb-stat__value">{escape(value)}</div>'
        f'<div class="sb-stat__note">{escape(note)}</div></div>'
    )


def _back_to_health_tools() -> None:
    if st.button(t("Health tools"), icon=":material/arrow_back:", key="health_back", type="tertiary"):
        st.session_state["app_view"] = "health"
        st.rerun()


def _account_menu(user_email: str, profile_count: int, auth_method: str, view: str) -> None:
    """Account dropdown at the top right of every screen: user, page navigation, sign-out."""
    short = t("Guest") if auth_method == "guest" else (user_email.split("@")[0] or t("Account"))
    if len(short) > 16:
        short = short[:15] + "\u2026"
    # The key includes the page: Streamlit keeps a popover open across reruns while its identity
    # is unchanged and offers no way to close it from code, so a new key per page makes the menu
    # start closed after you pick a page.
    with st.popover(
        short,
        icon=":material/account_circle:",
        key=f"account_menu_{view}",
    ), st.container(key="account_panel"):
        initial = escape((user_email[:1] or "G").upper())
        profile_text = t(
            "{count} profile" if profile_count == 1 else "{count} profiles", count=profile_count
        )
        st.html(
            f'<div class="sb-user"><div class="sb-avatar">{initial}</div>'
            f'<div><div class="sb-user__email">{escape(user_email)}</div>'
            f'<div class="sb-user__meta">{escape(profile_text)}</div></div></div>'
        )
        for view_key, label, icon in _NAV_ITEMS:
            if st.button(
                t(label),
                icon=icon,
                key=f"account_{view_key}",
                width="stretch",
                type="secondary" if view_key == _NAV_SECTION.get(view, view) else "tertiary",
            ):
                st.session_state["app_view"] = view_key
                st.rerun()
        st.divider()
        signout = t("Exit guest session" if auth_method == "guest" else "Sign out")
        if st.button(
            signout, icon=":material/logout:", key="account_signout", width="stretch", type="tertiary"
        ):
            language = current_language()
            st.session_state.clear()
            st.session_state["language"] = language
            if auth_method == "google":
                st.logout()
                st.stop()
            st.rerun()


def _next_saved_product_name(goods: list[StoredGood]) -> str:
    numbers = [
        int(match.group(1))
        for item in goods
        if (match := re.fullmatch(r"Saved Product (\d+)", item.name.strip(), re.IGNORECASE))
    ]
    return f"Saved Product {max(numbers, default=0) + 1}"


def _stage_extracted_scan(scan: ProductScan, goods: list[StoredGood]) -> None:
    en, pt = scan.ingredients_text_en.strip(), scan.ingredients_text_pt.strip()
    st.session_state["product_name_input"] = scan.product_name.strip() or _next_saved_product_name(goods)
    st.session_state["product_code_input"] = scan.product_code
    st.session_state["ingredients_input"] = en or pt
    st.session_state["contains_input"] = scan.contains_text_en.strip() or scan.contains_text_pt.strip()
    st.session_state["may_contain_input"] = scan.may_contain_text_en.strip() or scan.may_contain_text_pt.strip()
    st.session_state["label_language"] = "en" if en else ("pt" if pt else "unsupported")
    st.session_state["label_review_confirmed"] = False
    st.session_state["scan_uncertain_fields"] = scan.uncertain_fields
    st.session_state["active_label_source"] = "photo scan"
    st.session_state["scan_status"] = (
        "English was selected when available; Portuguese is used only when English was not found. "
        "Review the extracted text."
    )
    st.session_state["scan_review_mode"] = "photo"
    st.session_state["scan_review_open"] = True
    st.session_state.pop("label_data", None)


def _clear_selected_scan() -> None:
    for key in (
        "selected_scan_id",
        "label_data",
        "product_name_input",
        "product_code_input",
        "ingredients_input",
        "contains_input",
        "may_contain_input",
        "label_review_confirmed",
        "scan_uncertain_fields",
        "scan_status",
        "active_label_source",
    ):
        st.session_state.pop(key, None)


def _stage_saved_good(good: StoredGood) -> None:
    st.session_state["selected_scan_id"] = good.good_id
    st.session_state["product_name_input"] = good.name
    st.session_state["product_code_input"] = good.product_code
    st.session_state["ingredients_input"] = good.ingredients_text
    st.session_state["contains_input"] = good.contains_text
    st.session_state["may_contain_input"] = good.may_contain_text
    st.session_state["label_language"] = good.language
    st.session_state["label_review_confirmed"] = True
    st.session_state["scan_uncertain_fields"] = []
    st.session_state["active_label_source"] = "saved scan"
    label_language = cast(
        LabelLanguage, good.language if good.language in {"en", "pt"} else "unknown"
    )
    st.session_state["label_data"] = LabelExtraction(
        language=label_language,
        ingredients_text=good.ingredients_text or None,
        contains_text=good.contains_text or None,
        may_contain_text=good.may_contain_text or None,
        uncertain_fields=[],
        is_complete=bool(good.ingredients_text.strip()),
        human_reviewed=True,
    ).model_dump(mode="json")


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
        st.error(t_error(str(exc)))
        st.info(t("Check docs/LOGIN_AND_MONGODB.md for login and database setup."))
        st.stop()

    if st.session_state.get("active_user_key") != user_key:
        for key in (
            "active_profile_id", "label_data", "product_name_input", "product_code_input",
            "ingredients_input", "contains_input", "may_contain_input", "label_language",
            "label_review_confirmed", "scan_uncertain_fields", "scan_status",
            "active_label_source", "pending_allergen_additions", "messages",
            "pending_profile_change", "pending_scan_image_bytes", "pending_chat_text",
            "conversation_interaction_id",
            "scan_review_open", "scan_review_mode", "selected_scan_id",
        ):
            st.session_state.pop(key, None)
    st.session_state["active_auth_method"] = auth_method
    st.session_state["active_user_key"] = user_key
    st.session_state["_profiles_cache"] = profiles
    st.session_state["previous_goods_by_id"] = {item.good_id: item for item in goods}
    if saved_notice := st.session_state.pop("scan_review_status", None):
        st.toast(saved_notice, icon=":material/check_circle:")
    profile_ids = {item.profile_id for item in profiles}
    active_id = st.session_state.get("active_profile_id") or saved_active_id
    if active_id not in profile_ids:
        active_id = profiles[0].profile_id if profiles else None
    st.session_state["active_profile_id"] = active_id
    good_ids = {item.good_id for item in goods}
    if st.session_state.get("selected_scan_id") not in good_ids:
        st.session_state.pop("selected_scan_id", None)
    active = next((item for item in profiles if item.profile_id == active_id), None)
    selected = list(active.allergens.selected_allergens) if active else []
    pending_chat_text = st.session_state.pop("pending_chat_text", None)
    pending_scan = st.session_state.pop("pending_scan_image_bytes", None)
    if pending_scan:
        scan_context = ToolContext(
            active_profile=AllergenProfile(selected_allergens=selected),
            profiles=profiles,
            active_profile_id=active_id,
            pending_image_bytes=pending_scan,
            saved_goods=goods,
        )
        scan_turn = ask(
            t("Please read this label and tell me what you found."),
            scan_context.active_profile,
            None,
            language=current_language(),
            context=scan_context,
        )
        if scan_context.extracted_scan is not None:
            _stage_extracted_scan(scan_context.extracted_scan, goods)
        else:
            st.session_state["scan_status"] = scan_turn.answer

    def persist(updated: list[StoredAllergyProfile], new_active: str | None) -> None:
        if auth_method == "guest":
            st.session_state["guest_profiles"] = updated
        else:
            assert store is not None
            store.save_profiles(user_key, updated, new_active)
        st.session_state["_profiles_cache"] = updated
        st.session_state["active_profile_id"] = new_active

    view = st.session_state.get("app_view", "home")

    def header(title: str) -> None:
        # The account menu sits in its own zero-height bar that styles.css pins to the top right,
        # so it stays in place while the page scrolls.
        with st.container(key="account_bar", horizontal=True):
            language_switch()
            _account_menu(user_email, len(profiles), auth_method, view)
        st.title(title)

    @st.dialog(t("Delete profile?"))
    def confirm_delete_profile(profile_id: str, name: str) -> None:
        st.write(t("Are you sure you want to delete **{name}**?", name=name))
        st.caption(t("This can't be undone."))
        yes, no = st.columns(2)
        with yes:
            if st.button(
                t("Yes, delete"), key=f"yes_delete_profile_{profile_id}", type="primary", width="stretch"
            ):
                remaining = [p for p in profiles if p.profile_id != profile_id]
                next_active = (
                    active_id
                    if active_id != profile_id
                    else (remaining[0].profile_id if remaining else None)
                )
                persist(remaining, next_active)
                st.session_state.pop("active_profile_picker", None)
                st.rerun()
        with no:
            if st.button(t("No, keep it"), key=f"no_delete_profile_{profile_id}", width="stretch"):
                st.rerun()

    @st.dialog(t("Save this profile?"))
    def confirm_create_profile(draft: dict[str, Any]) -> None:
        question = (
            "Are you sure you want to store **{name}** in this guest session?"
            if auth_method == "guest"
            else "Are you sure you want to store **{name}** in our database?"
        )
        st.write(t(question, name=draft["name"]))
        yes, no = st.columns(2)
        with yes:
            if st.button(
                t("Yes, save profile"), type="primary", key="yes_create_profile", width="stretch"
            ):
                new_profile = StoredAllergyProfile(
                    uuid4().hex,
                    draft["name"],
                    AllergenProfile(selected_allergens=[AllergenId(v) for v in draft["allergens"]]),
                    draft["language"],
                )
                persist([*profiles, new_profile], new_profile.profile_id)
                st.rerun()
        with no:
            if st.button(t("No, cancel"), key="no_create_profile", width="stretch"):
                st.rerun()

    @st.dialog(t("Delete saved scan?"))
    def confirm_delete_good(good_id: str, name: str) -> None:
        st.write(t("Are you sure you want to delete **{name}**?", name=name))
        st.caption(t("This can't be undone."))
        yes, no = st.columns(2)
        with yes:
            if st.button(
                t("Yes, delete"), key=f"yes_history_{good_id}", type="primary", width="stretch"
            ):
                if auth_method == "guest":
                    st.session_state["guest_scanned_goods"] = [
                        g for g in goods if g.good_id != good_id
                    ]
                else:
                    assert store is not None
                    store.delete_scanned_good(user_key, good_id)
                if st.session_state.get("selected_scan_id") == good_id:
                    st.session_state.pop("selected_scan_id", None)
                    st.session_state.pop("label_data", None)
                st.rerun()
        with no:
            if st.button(t("No, keep it"), key=f"no_history_{good_id}", width="stretch"):
                st.rerun()

    def _render_scan_review_dialog(review_mode: str, *, show_heading: bool = True) -> None:
        title = "Enter label manually" if review_mode == "manual" else "Review scanned product"
        if show_heading:
            st.markdown(f"### :material/document_scanner: {t(title)}")
        st.caption(
            t(
                "Review the extracted text carefully. SafeBite will save this product to your "
                "scanning history when you confirm it. You can delete it later from history."
            )
        )
        if st.session_state.get("scan_uncertain_fields"):
            st.warning(t("Some extracted text may be unclear. Review and correct it before use."))
        with st.form("scan_review_form", border=False):
            st.text_input(t("Product name"), key="product_name_input")
            st.caption(t("Rename this item to keep it organised and find it quickly later."))
            st.text_area(
                t("Ingredients"),
                key="ingredients_input",
                height=115 if review_mode == "manual" else 170,
            )
            st.text_input(t("Contains"), key="contains_input")
            st.text_input(t("May contain"), key="may_contain_input")
            reviewed = st.checkbox(
                t("I reviewed the full package label and checked this text."),
                key="label_review_confirmed",
            )
            save = st.form_submit_button(
                t("Save reviewed product"), type="primary", width="stretch"
            )
        if save:
            if not reviewed:
                st.error(t("Confirm that you reviewed the complete package label first."))
            elif not st.session_state.get("ingredients_input", "").strip():
                st.error(t("Enter the full ingredient list before saving."))
            else:
                _save_current_label()
                good_id = _store_good(auth_method, user_key, store, goods)
                st.session_state["selected_scan_id"] = good_id
                st.session_state["scan_review_open"] = False
                st.session_state.pop("scan_status", None)
                st.session_state.pop("scan_uncertain_fields", None)
                st.session_state["scan_review_status"] = t(
                    "Saved {product} to scanning history.",
                    product=st.session_state.get("product_name_input", "Saved Product"),
                )
                st.rerun()

    @st.dialog(t("Review scanned product"), width="large")
    def scan_review_dialog() -> None:
        _render_scan_review_dialog("photo")

    @st.dialog(t("Enter label manually"), width="large")
    def manual_label_dialog() -> None:
        with st.container(key="manual_label_review"):
            _render_scan_review_dialog("manual", show_heading=False)

    if view == "health":
        header(t("Health tools"))
        st.caption(t("Quick calculators for adults. They give estimates, not medical advice."))
        bmi_col, tdee_col = st.columns(2, gap="medium")
        with bmi_col, st.container(border=True, key="health_card_bmi"):
            st.markdown(f"#### :material/monitor_weight: {t('BMI')}")
            st.write(t("Body mass index from your height and weight. You can save it to your profile."))
            if st.button(t("Calculate BMI"), type="primary", key="open_bmi", width="stretch"):
                st.session_state["app_view"] = "bmi"
                st.rerun()
        with tdee_col, st.container(border=True, key="health_card_tdee"):
            st.markdown(f"#### :material/local_fire_department: {t('TDEE')}")
            st.write(t("Total daily energy expenditure: about how many calories you burn in a day."))
            if st.button(t("Calculate TDEE"), type="primary", key="open_tdee", width="stretch"):
                st.session_state["app_view"] = "tdee"
                st.rerun()
        return

    if view == "bmi":
        _back_to_health_tools()
        header(t("BMI calculator"))
        saved_bmi: StoredBmi | None
        if auth_method == "guest":
            saved_bmi = st.session_state.get("guest_bmi")
        else:
            assert store is not None
            try:
                saved_bmi = store.load_bmi(user_key)
            except ProfileStoreError as exc:
                st.error(t_error(str(exc)))
                saved_bmi = None
        with st.form("bmi_form", border=True):
            height_col, weight_col = st.columns(2)
            with height_col:
                height_cm = st.number_input(
                    t("Height (cm)"), min_value=50.0, max_value=272.0, step=0.5, format="%.1f",
                    key="bmi_height",
                    value=saved_bmi.height_cm if saved_bmi else 170.0,
                )
            with weight_col:
                weight_kg = st.number_input(
                    t("Weight (kg)"), min_value=10.0, max_value=400.0, step=0.5, format="%.1f",
                    key="bmi_weight",
                    value=saved_bmi.weight_kg if saved_bmi else 70.0,
                )
            if st.form_submit_button(t("Calculate BMI"), type="primary"):
                bmi = bmi_value(height_cm, weight_kg)
                st.session_state["bmi_result"] = {
                    "bmi": bmi, "height_cm": height_cm, "weight_kg": weight_kg,
                }
        result = st.session_state.get("bmi_result")
        if result:
            category, tone = bmi_category(result["bmi"])
            _stat_card(
                t("Your BMI"), format_number(result["bmi"], 1), t(category), tone,
            )
            st.caption(
                t(
                    "Adult ranges: under 18.5 underweight, 18.5 to 24.9 healthy, 25 to 29.9 "
                    "overweight, 30 and over obesity. BMI does not account for muscle, age or build."
                )
            )
            save_label = (
                "Save BMI for this guest session"
                if auth_method == "guest"
                else "Save BMI to your profile"
            )
            if st.button(t(save_label), icon=":material/save:", key="save_bmi"):
                if auth_method == "guest":
                    st.session_state["guest_bmi"] = StoredBmi(
                        round(result["bmi"], 1), category, result["height_cm"],
                        result["weight_kg"], datetime.now(UTC),
                    )
                    st.toast(t("BMI saved for this guest session."), icon=":material/check:")
                    st.rerun()
                else:
                    assert store is not None
                    try:
                        store.save_bmi(
                            user_key, bmi=result["bmi"], category=category,
                            height_cm=result["height_cm"], weight_kg=result["weight_kg"],
                        )
                    except ProfileStoreError as exc:
                        st.error(t_error(str(exc)))
                    else:
                        st.toast(t("BMI saved to your profile."), icon=":material/check:")
                        st.rerun()
        if saved_bmi:
            st.caption(
                t(
                    "Last saved: BMI {bmi} ({category}) on {date}.",
                    bmi=format_number(saved_bmi.bmi, 1),
                    category=t(saved_bmi.category),
                    date=saved_bmi.saved_at.strftime("%Y-%m-%d"),
                )
            )
        return

    if view == "tdee":
        _back_to_health_tools()
        header(t("TDEE calculator"))
        with st.form("tdee_form", border=True):
            sex_col, age_col = st.columns(2)
            with sex_col:
                sex = st.radio(
                    t("Sex"), ["Female", "Male"], horizontal=True, format_func=t, key="tdee_sex"
                )
            with age_col:
                age = st.number_input(
                    t("Age"), min_value=15, max_value=100, value=30, step=1, key="tdee_age"
                )
            height_col, weight_col = st.columns(2)
            with height_col:
                height_cm = st.number_input(
                    t("Height (cm)"), min_value=50.0, max_value=272.0, value=170.0, step=0.5,
                    format="%.1f", key="tdee_height",
                )
            with weight_col:
                weight_kg = st.number_input(
                    t("Weight (kg)"), min_value=10.0, max_value=400.0, value=70.0, step=0.5,
                    format="%.1f", key="tdee_weight",
                )
            activity = st.selectbox(
                t("Activity level"), list(_ACTIVITY_LEVELS), format_func=t, key="tdee_activity"
            )
            if st.form_submit_button(t("Calculate TDEE"), type="primary"):
                bmr = bmr_mifflin(sex, int(age), height_cm, weight_kg)
                st.session_state["tdee_result"] = {
                    "bmr": bmr, "tdee": bmr * _ACTIVITY_LEVELS[activity],
                }
        result = st.session_state.get("tdee_result")
        if result:
            tdee_col, bmr_col = st.columns(2)
            with tdee_col:
                _stat_card(t("Your TDEE"), t("{value} kcal/day", value=format_number(result["tdee"])), t("Calories to maintain your weight"))
            with bmr_col:
                _stat_card(t("Your BMR"), t("{value} kcal/day", value=format_number(result["bmr"])), t("Calories burned at complete rest"), "info")
            st.caption(
                t(
                    "Rough guide: about {lose} kcal/day to lose and {gain} kcal/day to gain around "
                    "0.5 kg a week. Mifflin-St Jeor estimate for adults; talk to a professional "
                    "for personal advice.",
                    lose=format_number(result["tdee"] - 500),
                    gain=format_number(result["tdee"] + 500),
                )
            )
        return

    if view == "profile":
        header(t("Your profile"))
        st.caption(user_email)
        st.metric(t("Profiles"), len(profiles))
        st.write(t("Active profile: **{name}**", name=active.name if active else t("None")))
        st.write(t("Saved scans: **{count}**", count=len(goods)))
        if st.button(t("Manage profiles"), type="primary"):
            st.session_state["app_view"] = "manage_profiles"
            st.rerun()
        return

    if view == "manage_profiles":
        header(t("Manage profiles"))
        st.caption(t("Create and maintain a separate allergy profile for each person."))
        for profile in profiles:
            with st.container(border=True):
                st.markdown(f"**{profile.name}**" + (f" · {t('Active')}" if profile.profile_id == active_id else ""))
                with st.form(f"profile_edit_{profile.profile_id}"):
                    name = st.text_input(t("Profile name"), value=profile.name, key=f"profile_name_{profile.profile_id}")
                    allergens = st.multiselect(
                        t("Allergens"), placeholder=t("Choose options"), options=list(ALLERGENS), default=list(profile.allergens.selected_allergens),
                        format_func=lambda key: f"{ALLERGENS[key].name_en} / {ALLERGENS[key].name_pt}",
                        key=f"profile_allergens_{profile.profile_id}",
                    )
                    language = st.selectbox(t("Preferred language"), ["en", "pt"], index=["en", "pt"].index(profile.preferred_language), format_func=lambda code: "English" if code == "en" else "Português", key=f"profile_language_{profile.profile_id}")
                    save = st.form_submit_button(t("Save changes"))
                col_active, col_delete = st.columns(2)
                with col_active:
                    if st.button(t("Use this profile"), key=f"use_profile_{profile.profile_id}", disabled=active_id == profile.profile_id):
                        persist(profiles, profile.profile_id)
                        st.session_state["app_view"] = "home"
                        st.rerun()
                with col_delete:
                    if st.button(t("Delete profile"), key=f"ask_delete_profile_{profile.profile_id}"):
                        confirm_delete_profile(profile.profile_id, profile.name)
                if save:
                    clean_name = name.strip()
                    if not clean_name or not allergens:
                        st.error(t("Enter a profile name and choose at least one allergen."))
                    elif any(p.profile_id != profile.profile_id and p.name.casefold() == clean_name.casefold() for p in profiles):
                        st.error(t("Profile names must be unique."))
                    else:
                        replacement = StoredAllergyProfile(profile.profile_id, clean_name, AllergenProfile(selected_allergens=allergens), language)
                        persist([replacement if p.profile_id == profile.profile_id else p for p in profiles], active_id)
                        st.rerun()

        st.subheader(t("Create a profile"))
        with st.form("new_profile_form"):
            name = st.text_input(t("Name"), placeholder=t("e.g. My profile"), key="new_profile_name")
            allergens = cast(
                list[AllergenId],
                st.multiselect(
                    t("Allergens"),
                    placeholder=t("Choose options"),
                    options=list(ALLERGENS),
                    format_func=lambda key: f"{ALLERGENS[key].name_en} / {ALLERGENS[key].name_pt}",
                    key="new_profile_allergens",
                ),
            )
            language = st.selectbox(
                t("Preferred language"),
                ["en", "pt"],
                index=["en", "pt"].index(current_language()),
                format_func=lambda code: LANGUAGES[code],
                key="new_profile_language",
            )
            create = st.form_submit_button(t("Create profile"))
        if create:
            if not name.strip() or not allergens:
                st.error(t("Enter a name and choose at least one allergen."))
            elif any(p.name.casefold() == name.strip().casefold() for p in profiles):
                st.error(t("Profile names must be unique."))
            else:
                confirm_create_profile(
                    {
                        "name": name.strip(),
                        "allergens": [a.value for a in allergens],
                        "language": language,
                    }
                )
        return

    if view == "history":
        header(t("Scanning history"))
        st.caption(t("Saved label text only. Uploaded photos are never saved to history."))
        for good in goods:
            with st.container(border=True):
                st.markdown(f"**{_product_name(good.name)}**" + (f" · `{good.product_code}`" if good.product_code else ""))
                st.caption(f"{good.language.upper()} · {good.saved_at.strftime('%Y-%m-%d %H:%M UTC')}")
                st.write(good.ingredients_text[:240] + ("…" if len(good.ingredients_text) > 240 else ""))
                with st.expander(t("Show full label")):
                    st.write(good.ingredients_text)
                    if good.contains_text: st.write(t("Contains:"), good.contains_text)
                    if good.may_contain_text: st.write(t("May contain:"), good.may_contain_text)
                if st.button(t("Use this label"), key=f"use_history_{good.good_id}"):
                    _stage_saved_good(good)
                    st.session_state["app_view"] = "home"
                    st.rerun()
                if st.button(t("Delete"), key=f"delete_history_{good.good_id}"):
                    confirm_delete_good(good.good_id, _product_name(good.name))
        if not goods: st.info(t("No saved scans yet."))
        return

    if not st.session_state.get("messages"):
        st.session_state["messages"] = [{"role": "assistant", "content": "Choose a profile and add a label, then ask me to check it.", "canned": True}]
    with st.sidebar:
        st.html(wordmark_html(220))
        st.markdown(f"### {t('Active profile')}")
        if profiles:
            picked = st.selectbox(
                t("Choose a profile"), [p.profile_id for p in profiles],
                index=[p.profile_id for p in profiles].index(active_id),
                format_func=lambda pid: next(p.name for p in profiles if p.profile_id == pid),
                key="active_profile_picker",
            )
            if picked != active_id:
                st.session_state["active_profile_id"] = picked
                st.session_state.pop("conversation_interaction_id", None)
                if auth_method != "guest":
                    assert store is not None
                    store.save_profiles(user_key, profiles, picked)
                st.rerun()
            st.caption(", ".join(_allergen_name(a) for a in selected))
        else:
            st.info(t("No allergy profiles yet."))
            if st.button(t("Create a profile"), key="sidebar_create_profile"):
                st.session_state["app_view"] = "manage_profiles"
                st.rerun()

    header(t("Check a food label"))

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            # Fixed app messages follow the site language; model answers stay as they were written.
            content = message["content"]
            st.markdown(t_error(content) if message.get("canned") else content)
            _show_assessment(message.get("assessment"), message.get("language"))
    if st.session_state.pop("scroll_chat", False):
        st.html(_SCROLL_TO_BOTTOM, unsafe_allow_javascript=True)
    # Chat bar pinned to the bottom of the page: camera button, then the chat input (+ attaches a
    # photo). The column sizes are overridden in styles.css so the camera column fits its button.
    selected_good = next(
        (item for item in goods if item.good_id == st.session_state.get("selected_scan_id")),
        None,
    )
    with st.bottom, st.container(key="chat_bar"):
        if selected_good:
            with st.container(key="selected_scan_chip"):
                chip_col, close_col = st.columns(
                    [20, 1], gap="small", vertical_alignment="center"
                )
                with chip_col:
                    st.html(
                        '<div class="sb-scan-chip">'
                        '<span class="sb-scan-chip__icon">&#128196;</span>'
                        f'<span>{escape(selected_good.name)}</span>'
                        '</div>'
                    )
                with close_col:
                    if st.button(
                        "",
                        icon=":material/close:",
                        key="unselect_current_scan",
                        help=t("Remove this label from the chat"),
                    ):
                        _clear_selected_scan()
                        st.rerun()
        camera_col, manual_col, chat_col = st.columns(
            [1, 1, 20], gap="small", vertical_alignment="center", wrap=False
        )
        with camera_col:
            if st.button(
                "",
                icon=":material/photo_camera:",
                key="camera_open",
                help=t("Scan a label with the camera. You can also attach a photo with +."),
            ):
                st.session_state["camera_generation"] = (
                    st.session_state.get("camera_generation", 0) + 1
                )
                _camera_dialog()
        with manual_col:
            if st.button(
                "",
                icon=":material/edit_note:",
                key="manual_label_open",
                help=t("Enter a label manually"),
            ):
                st.session_state["product_name_input"] = _next_saved_product_name(goods)
                st.session_state["product_code_input"] = ""
                st.session_state["ingredients_input"] = ""
                st.session_state["contains_input"] = ""
                st.session_state["may_contain_input"] = ""
                st.session_state["label_language"] = "unknown"
                st.session_state["label_review_confirmed"] = False
                st.session_state["scan_uncertain_fields"] = []
                st.session_state["active_label_source"] = "manual entry"
                st.session_state["scan_review_mode"] = "manual"
                st.session_state["scan_review_open"] = True
                st.rerun()
        with chat_col:
            submission = st.chat_input(
                t("Ask SafeBite to check this label"),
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
                st.rerun()
        else:
            prompt = str(submission).strip() or pending_chat_text
    if prompt:
        st.session_state.messages.append({"role": "user", "content": prompt})
        # Show the question straight away, with typing dots while the agent works.
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            st.html(_typing_dots() + _SCROLL_TO_BOTTOM, unsafe_allow_javascript=True)
            pending = explicit_allergy_additions(prompt, selected)
            assessment_data = None
            language = current_language()
            canned = True  # fixed English text, translated when displayed
            if pending:
                st.session_state["pending_allergen_additions"] = [item.value for item in pending]
                response = "I noticed a new allergy. Would you like to add it to the active profile?"
            elif quick := basic_reply(prompt, language):
                response = quick
                canned = False
            else:
                context = ToolContext(
                    active_profile=AllergenProfile(selected_allergens=selected),
                    reviewed_label=(
                        LabelExtraction.model_validate(st.session_state.label_data)
                        if st.session_state.get("label_data")
                        else None
                    ),
                    profiles=profiles,
                    active_profile_id=active_id,
                    pending_image_bytes=st.session_state.get("pending_scan_image_bytes"),
                    saved_goods=goods,
                    selected_good_id=st.session_state.get("selected_scan_id"),
                )
                turn = ask(
                    prompt,
                    context.active_profile,
                    context.reviewed_label,
                    language=language,
                    context=context,
                    previous_interaction_id=st.session_state.get("conversation_interaction_id"),
                )
                response = turn.answer
                canned = turn.outcome != "answered"
                if turn.assessment: assessment_data = turn.assessment.model_dump(mode="json")
                if turn.interaction_id:
                    st.session_state["conversation_interaction_id"] = turn.interaction_id
                if context.extracted_scan is not None:
                    _stage_extracted_scan(context.extracted_scan, goods)
                    st.session_state.pop("pending_scan_image_bytes", None)
                if context.selected_good_id:
                    selected_saved_good = next(
                        (item for item in goods if item.good_id == context.selected_good_id),
                        None,
                    )
                    if selected_saved_good:
                        _stage_saved_good(selected_saved_good)
                if context.profiles != profiles or context.active_profile_id != active_id:
                    st.session_state.pop("conversation_interaction_id", None)
                    persist(context.profiles, context.active_profile_id)
                if context.pending_profile_change is not None:
                    st.session_state["pending_profile_change"] = (
                        context.pending_profile_change.to_dict()
                    )
        st.session_state.messages.append({"role": "assistant", "content": response, "assessment": assessment_data, "canned": canned, "language": language})
        st.session_state["scroll_chat"] = True
        st.rerun()
    if st.session_state.get("pending_allergen_additions"):
        pending = [AllergenId(value) for value in st.session_state["pending_allergen_additions"]]
        st.warning(t("Add {allergens} to the active profile?", allergens=", ".join(_allergen_name(item) for item in pending)))
        yes, no = st.columns(2)
        with yes:
            if st.button(t("Yes, add"), type="primary", key="yes_add_allergens"):
                if active:
                    merged = list(dict.fromkeys([*selected, *pending]))
                    replacement = StoredAllergyProfile(active.profile_id, active.name, AllergenProfile(selected_allergens=merged), active.preferred_language)
                    persist([replacement if p.profile_id == active.profile_id else p for p in profiles], active.profile_id)
                    st.session_state.pop("conversation_interaction_id", None)
                st.session_state.pop("pending_allergen_additions", None)
                st.rerun()
        with no:
            if st.button(t("No, keep unchanged"), key="no_add_allergens"):
                st.session_state.pop("pending_allergen_additions", None)
                st.rerun()
    if st.session_state.get("pending_profile_change"):
        request = ProfileChangeRequest.from_dict(st.session_state["pending_profile_change"])
        if request.operation == "delete":
            question = t("Confirm deleting the profile **{profile}**?", profile=request.profile_name)
        else:
            allergen_names = ", ".join(_allergen_name(item) for item in request.allergens)
            question = t(
                "Confirm removing {allergens} from **{profile}**?",
                allergens=allergen_names,
                profile=request.profile_name,
            )
        st.warning(question)
        yes, no = st.columns(2)
        with yes:
            if st.button(t("Yes, confirm"), type="primary", key="confirm_agent_profile_change"):
                try:
                    updated, next_active = apply_profile_change(profiles, active_id, request)
                    persist(updated, next_active)
                    st.session_state.pop("conversation_interaction_id", None)
                    st.session_state.pop("pending_profile_change", None)
                    messages = st.session_state.setdefault("messages", [])
                    if request.operation == "delete":
                        success = t(
                            "Successfully deleted profile **{profile}**.",
                            profile=request.profile_name,
                        )
                    else:
                        success = t(
                            "Successfully removed {allergens} from **{profile}**.",
                            allergens=", ".join(
                                _allergen_name(item) for item in request.allergens
                            ),
                            profile=request.profile_name,
                        )
                    success_message = {"role": "assistant", "content": success, "canned": False}
                    if messages and messages[-1].get("role") == "assistant":
                        messages[-1] = {**messages[-1], **success_message}
                    else:
                        messages.append(success_message)
                    st.rerun()
                except (ProfileStoreError, ValueError) as error:
                    st.error(t_error(str(error)))
        with no:
            if st.button(t("No, cancel"), key="cancel_agent_profile_change"):
                st.session_state.pop("pending_profile_change", None)
                st.rerun()
    if st.session_state.get("scan_review_open"):
        if st.session_state.get("scan_review_mode") == "manual":
            manual_label_dialog()
        else:
            scan_review_dialog()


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


def _store_good(
    auth_method: str,
    user_key: str,
    store: MongoProfileStore | None,
    goods: list[StoredGood],
) -> str:
    extraction = LabelExtraction.model_validate(st.session_state["label_data"])
    name = st.session_state.get("product_name_input", "").strip() or "Scanned product"
    code = st.session_state.get("product_code_input", "").strip()
    values = {
        "name": name,
        "product_code": code,
        "ingredients_text": extraction.ingredients_text or "",
        "contains_text": extraction.contains_text or "",
        "may_contain_text": extraction.may_contain_text or "",
        "language": extraction.language,
        "source": st.session_state.get("active_label_source", "manual entry"),
    }
    if auth_method == "guest":
        record = StoredGood(uuid4().hex, saved_at=datetime.now(UTC), **values)
        st.session_state["guest_scanned_goods"] = [record, *goods]
        return record.good_id
    else:
        assert store is not None
        return store.save_scanned_good(user_key, **values)


# Result card -------------------------------------------------------------------------------
# state -> (title, CSS variant). Titles match the result states in docs/SAFETY.md. The icon for
# each variant is drawn in styles.css.
_RESULT_STYLE = {
    "risk_found": ("Risk found", "risk"),
    "possible_risk": ("Possible risk", "possible"),
    "cannot_assess": ("Cannot assess", "cannot"),
    "no_match_found_in_readable_text": ("No match found in readable text", "none"),
}
_EVIDENCE_WHERE = {
    "ingredients": "in the ingredients",
    "contains": "in the \u201cContains\u201d statement",
    "may_contain": "in the \u201cMay contain\u201d statement",
}


def _highlight_quote(quote: str, allergen: AllergenReference) -> str:
    """Escape a label quote for HTML and mark the reviewed allergen terms inside it.

    Purely visual: the quote and the risk state come from the checker, not from this function.
    """
    terms = sorted(
        {term for term in (*allergen.match_terms_en, *allergen.match_terms_pt) if term},
        key=len,
        reverse=True,
    )
    if not terms:
        return escape(quote)
    pattern = re.compile(
        r"(?<!\w)(?:" + "|".join(re.escape(term) for term in terms) + r")(?!\w)", re.IGNORECASE
    )
    parts: list[str] = []
    last = 0
    for match in pattern.finditer(quote):
        parts.append(escape(quote[last : match.start()]))
        parts.append(f"<mark>{escape(match.group(0))}</mark>")
        last = match.end()
    parts.append(escape(quote[last:]))
    return "".join(parts)


def _show_assessment(data: dict[str, Any] | None, language: str | None = None) -> None:
    """Draw the result card in the language its explanation was written in."""
    if data is None:
        return
    assessment = RiskAssessment.model_validate(data)
    title, variant = _RESULT_STYLE.get(assessment.state, _RESULT_STYLE["cannot_assess"])
    chips: list[str] = []
    evidence_blocks: list[str] = []
    seen_chips: set[AllergenId] = set()
    seen_evidence: set[tuple[AllergenId, str, str]] = set()
    for evidence in assessment.evidence:
        evidence_key = (evidence.allergen_id, evidence.evidence_type, evidence.quote)
        if evidence_key in seen_evidence:
            continue
        seen_evidence.add(evidence_key)
        allergen = ALLERGENS[evidence.allergen_id]
        name = f"{allergen.name_en} / {allergen.name_pt}"
        where = t(_EVIDENCE_WHERE.get(evidence.location, evidence.location), language=language)
        kind = t(evidence.evidence_type.replace("_", " "), language=language)
        annex = t("Annex II", language=language)
        if evidence.allergen_id not in seen_chips:
            chips.append(f'<span class="sb-chip">{escape(name)}</span>')
            seen_chips.add(evidence.allergen_id)
        evidence_blocks.append(
            '<div class="sb-evidence">'
            f'<blockquote class="sb-quote">{_highlight_quote(evidence.quote, allergen)}</blockquote>'
            f'<div class="sb-evidence__meta">{escape(name)} \u00b7 {escape(kind)} \u00b7 '
            f"{escape(where)} \u00b7 {escape(annex)} ({escape(evidence.source_version)})</div>"
            "</div>"
        )
    chips_html = f'<div class="sb-result__chips">{"".join(chips)}</div>' if chips else ""
    st.html(
        f'<div class="sb-result sb-result--{variant}" role="status">'
        '<div class="sb-result__head"><span class="sb-result__icon" aria-hidden="true"></span>'
        f"<span>{escape(t(title, language=language))}</span></div>"
        f'<p class="sb-result__text">{escape(assessment.explanation)}</p>'
        f"{chips_html}{''.join(evidence_blocks)}"
        f'<div class="sb-result__foot">{escape(t("Always verify against the printed package.", language=language))}</div>'
        "</div>"
    )
