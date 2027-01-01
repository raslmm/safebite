"""Authenticated SafeBite screens: account menu, profiles, history, and label chat."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from html import escape
from pathlib import Path
from typing import Any
from uuid import uuid4

import streamlit as st
from pydantic import ValidationError

from safebite_agent.agent import ask, basic_reply
from safebite_agent.allergen_reference import EU_ALLERGEN_CATALOG
from safebite_agent.product_scanner import ProductScanError, extract_label_from_image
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
    NutritionComparison,
    NutritionFacts,
    NutritionLimits,
    RiskAssessment,
)

ALLERGENS = {item.allergen_id: item for item in EU_ALLERGEN_CATALOG.allergens}
_WORDMARK_PATH = Path(__file__).resolve().parent.parent / "assets" / "safebite-wordmark.png"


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
_TYPING_DOTS = (
    '<div class="sb-typing" role="status" aria-label="SafeBite is checking">'
    "<span></span><span></span><span></span></div>"
)


_NAV_ITEMS = (
    ("home", "Label checker", ":material/fact_check:"),
    ("health", "Health tools", ":material/monitor_heart:"),
    ("profile", "Profile overview", ":material/account_circle:"),
    ("manage_profiles", "Manage profiles", ":material/tune:"),
    ("history", "Scanning history", ":material/history:"),
)


NUTRIENT_LABELS = {
    "energy_kcal": "Energy (kcal)",
    "fat_g": "Fat (g)",
    "saturated_fat_g": "of which saturates (g)",
    "carbohydrate_g": "Carbohydrate (g)",
    "sugars_g": "of which sugars (g)",
    "fibre_g": "Fibre (g)",
    "protein_g": "Protein (g)",
    "salt_g": "Salt (g)",
}
LIMIT_LABELS = {
    "max_energy_kcal": "Max energy (kcal)",
    "max_fat_g": "Max fat (g)",
    "max_saturated_fat_g": "Max saturates (g)",
    "max_sugars_g": "Max sugars (g)",
    "max_salt_g": "Max salt (g)",
}
_BASIS_OPTIONS = ["per_100g", "per_100ml"]


def _set_nutrition_inputs(facts: NutritionFacts | None) -> None:
    """Load values into the review widgets (before they are drawn on this run)."""
    st.session_state["nutrition_basis_input"] = facts.basis if facts else "per_100g"
    for field in NUTRIENT_LABELS:
        st.session_state[f"nutrition_{field}_input"] = getattr(facts, field) if facts else None


def _nutrition_inputs() -> None:
    """Review widgets for the per-100 g table. Empty boxes mean "not printed"."""
    st.markdown("**Nutrition per 100 g / 100 ml** (optional)")
    st.radio(
        "Column used", _BASIS_OPTIONS, horizontal=True, key="nutrition_basis_input",
        format_func=lambda b: "per 100 g" if b == "per_100g" else "per 100 ml",
    )
    for field, label in NUTRIENT_LABELS.items():
        st.number_input(
            label, min_value=0.0, step=0.1, value=None, key=f"nutrition_{field}_input"
        )


def _reviewed_nutrition() -> NutritionFacts | None:
    """Build the reviewed values; raises ValidationError for impossible numbers."""
    values = {
        field: st.session_state.get(f"nutrition_{field}_input") for field in NUTRIENT_LABELS
    }
    values = {k: v for k, v in values.items() if v is not None}
    if not values:
        return None
    return NutritionFacts(
        basis=st.session_state.get("nutrition_basis_input", "per_100g"), **values
    )


def _limit_inputs(prefix: str, current: NutritionLimits | None) -> dict[str, float | None]:
    """Optional per-100 g limits for a profile form. Returns raw values for validation."""
    with st.expander("Nutrition limits per 100 g (optional)"):
        st.caption("Leave a box empty for no limit. These are your own preferences, not advice.")
        return {
            field: st.number_input(
                label, min_value=0.0, step=0.1,
                value=getattr(current, field) if current else None,
                key=f"{prefix}_{field}",
            )
            for field, label in LIMIT_LABELS.items()
        }


def _limits_from(values: dict[str, float | None]) -> NutritionLimits | None:
    """Turn form values into limits; zero or empty means no limit."""
    limits = NutritionLimits(**{k: v for k, v in values.items() if v})
    return limits if limits.has_limits() else None


_LEVEL_ICON = {"low": "🟢", "medium": "🟠", "high": "🔴", None: "⚪"}


def _show_nutrition(data: dict[str, Any] | None) -> None:
    """Draw the nutrition card from the Python comparison, never from model text."""
    if not data:
        return
    result = NutritionComparison.model_validate(data)
    with st.container(border=True):
        unit = "100 ml" if result.basis == "per_100ml" else "100 g"
        st.markdown(f"**Nutrition per {unit}**")
        for row in result.nutrients:
            label = NUTRIENT_LABELS[row.nutrient.value]
            limit = f" · your limit {row.user_limit:g}" if row.user_limit is not None else ""
            flag = " · **over your limit**" if row.over_user_limit else ""
            st.markdown(f"{_LEVEL_ICON[row.level]} {label}: **{row.value:g}**{limit}{flag}")
        st.caption(
            f"{result.explanation} Colours use the UK FSA front-of-pack criteria. "
            "Values come from the reviewed label. Not dietary or medical advice."
        )


@st.dialog("Scan a label")
def _camera_dialog() -> None:
    st.caption(
        "Fill the frame with the ingredient list and hold steady so the text is sharp. "
        "The photo is sent to an AI model to read the label text and is not stored."
    )
    generation = st.session_state.get("camera_generation", 0)
    photo = st.camera_input(
        "Ingredient list", key=f"camera_photo_{generation}", label_visibility="collapsed"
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
    if st.button("Health tools", icon=":material/arrow_back:", key="health_back", type="tertiary"):
        st.session_state["app_view"] = "health"
        st.rerun()


def _account_menu(user_email: str, profile_count: int, auth_method: str, view: str) -> None:
    """Account dropdown at the top right of every screen: user, page navigation, sign-out."""
    short = "Guest" if auth_method == "guest" else (user_email.split("@")[0] or "Account")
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
        plural = "" if profile_count == 1 else "s"
        st.html(
            f'<div class="sb-user"><div class="sb-avatar">{initial}</div>'
            f'<div><div class="sb-user__email">{escape(user_email)}</div>'
            f'<div class="sb-user__meta">{profile_count} profile{plural}</div></div></div>'
        )
        for view_key, label, icon in _NAV_ITEMS:
            if st.button(
                label,
                icon=icon,
                key=f"account_{view_key}",
                width="stretch",
                type="secondary" if view_key == _NAV_SECTION.get(view, view) else "tertiary",
            ):
                st.session_state["app_view"] = view_key
                st.rerun()
        st.divider()
        signout = "Exit guest session" if auth_method == "guest" else "Sign out"
        if st.button(
            signout, icon=":material/logout:", key="account_signout", width="stretch", type="tertiary"
        ):
            st.session_state.clear()
            if auth_method == "google":
                st.logout()
                st.stop()
            st.rerun()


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
        _set_nutrition_inputs(scan.nutrition_per_100)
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
        with st.container(key="account_bar"):
            _account_menu(user_email, len(profiles), auth_method, view)
        st.title(title)

    @st.dialog("Delete profile?")
    def confirm_delete_profile(profile_id: str, name: str) -> None:
        st.write(f"Are you sure you want to delete **{name}**?")
        st.caption("This can't be undone.")
        yes, no = st.columns(2)
        with yes:
            if st.button(
                "Yes, delete", key=f"yes_delete_profile_{profile_id}", type="primary", width="stretch"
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
            if st.button("No, keep it", key=f"no_delete_profile_{profile_id}", width="stretch"):
                st.rerun()

    @st.dialog("Save this profile?")
    def confirm_create_profile(draft: dict[str, Any]) -> None:
        destination = "in this guest session" if auth_method == "guest" else "in our database"
        st.write(f"Are you sure you want to store **{draft['name']}** {destination}?")
        yes, no = st.columns(2)
        with yes:
            if st.button(
                "Yes, save profile", type="primary", key="yes_create_profile", width="stretch"
            ):
                new_profile = StoredAllergyProfile(
                    uuid4().hex,
                    draft["name"],
                    AllergenProfile(selected_allergens=[AllergenId(v) for v in draft["allergens"]]),
                    draft["language"],
                    _limits_from(draft.get("nutrition_limits", {})),
                )
                persist([*profiles, new_profile], new_profile.profile_id)
                st.rerun()
        with no:
            if st.button("No, cancel", key="no_create_profile", width="stretch"):
                st.rerun()

    @st.dialog("Delete saved scan?")
    def confirm_delete_good(good_id: str, name: str) -> None:
        st.write(f"Are you sure you want to delete **{name}**?")
        st.caption("This can't be undone.")
        yes, no = st.columns(2)
        with yes:
            if st.button(
                "Yes, delete", key=f"yes_history_{good_id}", type="primary", width="stretch"
            ):
                if auth_method == "guest":
                    st.session_state["guest_scanned_goods"] = [
                        g for g in goods if g.good_id != good_id
                    ]
                else:
                    assert store is not None
                    store.delete_scanned_good(user_key, good_id)
                st.rerun()
        with no:
            if st.button("No, keep it", key=f"no_history_{good_id}", width="stretch"):
                st.rerun()

    if view == "health":
        header("Health tools")
        st.caption("Quick calculators for adults. They give estimates, not medical advice.")
        bmi_col, tdee_col = st.columns(2, gap="medium")
        with bmi_col, st.container(border=True, key="health_card_bmi"):
            st.markdown("#### :material/monitor_weight: BMI")
            st.write("Body mass index from your height and weight. You can save it to your profile.")
            if st.button("Calculate BMI", type="primary", key="open_bmi", width="stretch"):
                st.session_state["app_view"] = "bmi"
                st.rerun()
        with tdee_col, st.container(border=True, key="health_card_tdee"):
            st.markdown("#### :material/local_fire_department: TDEE")
            st.write("Total daily energy expenditure: about how many calories you burn in a day.")
            if st.button("Calculate TDEE", type="primary", key="open_tdee", width="stretch"):
                st.session_state["app_view"] = "tdee"
                st.rerun()
        return

    if view == "bmi":
        _back_to_health_tools()
        header("BMI calculator")
        saved_bmi: StoredBmi | None
        if auth_method == "guest":
            saved_bmi = st.session_state.get("guest_bmi")
        else:
            assert store is not None
            try:
                saved_bmi = store.load_bmi(user_key)
            except ProfileStoreError as exc:
                st.error(str(exc))
                saved_bmi = None
        with st.form("bmi_form", border=True):
            height_col, weight_col = st.columns(2)
            with height_col:
                height_cm = st.number_input(
                    "Height (cm)", min_value=50.0, max_value=272.0, step=0.5, format="%.1f",
                    value=saved_bmi.height_cm if saved_bmi else 170.0,
                )
            with weight_col:
                weight_kg = st.number_input(
                    "Weight (kg)", min_value=10.0, max_value=400.0, step=0.5, format="%.1f",
                    value=saved_bmi.weight_kg if saved_bmi else 70.0,
                )
            if st.form_submit_button("Calculate BMI", type="primary"):
                bmi = bmi_value(height_cm, weight_kg)
                st.session_state["bmi_result"] = {
                    "bmi": bmi, "height_cm": height_cm, "weight_kg": weight_kg,
                }
        result = st.session_state.get("bmi_result")
        if result:
            category, tone = bmi_category(result["bmi"])
            _stat_card(
                "Your BMI", f"{result['bmi']:.1f}", category, tone,
            )
            st.caption(
                "Adult ranges: under 18.5 underweight, 18.5 to 24.9 healthy, 25 to 29.9 "
                "overweight, 30 and over obesity. BMI does not account for muscle, age or build."
            )
            where = "for this guest session" if auth_method == "guest" else "to your profile"
            if st.button(f"Save BMI {where}", icon=":material/save:", key="save_bmi"):
                if auth_method == "guest":
                    st.session_state["guest_bmi"] = StoredBmi(
                        round(result["bmi"], 1), category, result["height_cm"],
                        result["weight_kg"], datetime.now(UTC),
                    )
                    st.toast("BMI saved for this guest session.", icon=":material/check:")
                    st.rerun()
                else:
                    assert store is not None
                    try:
                        store.save_bmi(
                            user_key, bmi=result["bmi"], category=category,
                            height_cm=result["height_cm"], weight_kg=result["weight_kg"],
                        )
                    except ProfileStoreError as exc:
                        st.error(str(exc))
                    else:
                        st.toast("BMI saved to your profile.", icon=":material/check:")
                        st.rerun()
        if saved_bmi:
            st.caption(
                f"Last saved: BMI {saved_bmi.bmi:.1f} ({saved_bmi.category}) on "
                f"{saved_bmi.saved_at.strftime('%Y-%m-%d')}."
            )
        return

    if view == "tdee":
        _back_to_health_tools()
        header("TDEE calculator")
        with st.form("tdee_form", border=True):
            sex_col, age_col = st.columns(2)
            with sex_col:
                sex = st.radio("Sex", ["Female", "Male"], horizontal=True)
            with age_col:
                age = st.number_input("Age", min_value=15, max_value=100, value=30, step=1)
            height_col, weight_col = st.columns(2)
            with height_col:
                height_cm = st.number_input(
                    "Height (cm)", min_value=50.0, max_value=272.0, value=170.0, step=0.5, format="%.1f"
                )
            with weight_col:
                weight_kg = st.number_input(
                    "Weight (kg)", min_value=10.0, max_value=400.0, value=70.0, step=0.5, format="%.1f"
                )
            activity = st.selectbox("Activity level", list(_ACTIVITY_LEVELS))
            if st.form_submit_button("Calculate TDEE", type="primary"):
                bmr = bmr_mifflin(sex, int(age), height_cm, weight_kg)
                st.session_state["tdee_result"] = {
                    "bmr": bmr, "tdee": bmr * _ACTIVITY_LEVELS[activity],
                }
        result = st.session_state.get("tdee_result")
        if result:
            tdee_col, bmr_col = st.columns(2)
            with tdee_col:
                _stat_card("Your TDEE", f"{result['tdee']:,.0f} kcal/day", "Calories to maintain your weight")
            with bmr_col:
                _stat_card("Your BMR", f"{result['bmr']:,.0f} kcal/day", "Calories burned at complete rest", "info")
            st.caption(
                f"Rough guide: about {result['tdee'] - 500:,.0f} kcal/day to lose and "
                f"{result['tdee'] + 500:,.0f} kcal/day to gain around 0.5 kg a week. "
                "Mifflin-St Jeor estimate for adults; talk to a professional for personal advice."
            )
        return

    if view == "profile":
        header("Your profile")
        st.caption(user_email)
        st.metric("Profiles", len(profiles))
        st.write(f"Active profile: **{active.name if active else 'None'}**")
        st.write(f"Saved scans: **{len(goods)}**")
        if st.button("Manage profiles", type="primary"):
            st.session_state["app_view"] = "manage_profiles"
            st.rerun()
        return

    if view == "manage_profiles":
        header("Manage profiles")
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
                    limit_values = _limit_inputs(f"profile_limits_{profile.profile_id}", profile.nutrition_limits)
                    save = st.form_submit_button("Save changes")
                col_active, col_delete = st.columns(2)
                with col_active:
                    if st.button("Use this profile", key=f"use_profile_{profile.profile_id}", disabled=active_id == profile.profile_id):
                        persist(profiles, profile.profile_id)
                        st.session_state["app_view"] = "home"
                        st.rerun()
                with col_delete:
                    if st.button("Delete profile", key=f"ask_delete_profile_{profile.profile_id}"):
                        confirm_delete_profile(profile.profile_id, profile.name)
                if save:
                    clean_name = name.strip()
                    if not clean_name or not allergens:
                        st.error("Enter a profile name and choose at least one allergen.")
                    elif any(p.profile_id != profile.profile_id and p.name.casefold() == clean_name.casefold() for p in profiles):
                        st.error("Profile names must be unique.")
                    else:
                        replacement = StoredAllergyProfile(profile.profile_id, clean_name, AllergenProfile(selected_allergens=allergens), language, _limits_from(limit_values))
                        persist([replacement if p.profile_id == profile.profile_id else p for p in profiles], active_id)
                        st.rerun()

        st.subheader("Create a profile")
        with st.form("new_profile_form"):
            name = st.text_input("Name", placeholder="e.g. My profile")
            allergens = st.multiselect("Allergens", options=list(ALLERGENS), format_func=lambda key: f"{ALLERGENS[key].name_en} / {ALLERGENS[key].name_pt}", key="new_profile_allergens")
            language = st.selectbox("Preferred language", ["en", "pt"], format_func=lambda code: "English" if code == "en" else "Português", key="new_profile_language")
            new_limit_values = _limit_inputs("new_profile_limits", None)
            create = st.form_submit_button("Create profile")
        if create:
            if not name.strip() or not allergens:
                st.error("Enter a name and choose at least one allergen.")
            elif any(p.name.casefold() == name.strip().casefold() for p in profiles):
                st.error("Profile names must be unique.")
            else:
                confirm_create_profile(
                    {
                        "name": name.strip(),
                        "allergens": [a.value for a in allergens],
                        "language": language,
                        "nutrition_limits": new_limit_values,
                    }
                )
        return

    if view == "history":
        header("Scanning history")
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
                    _set_nutrition_inputs(good.nutrition)
                    st.session_state["label_data"] = LabelExtraction(
                        language=good.language,
                        ingredients_text=good.ingredients_text or None,
                        contains_text=good.contains_text or None,
                        may_contain_text=good.may_contain_text or None,
                        uncertain_fields=[], is_complete=True, human_reviewed=True,
                        nutrition=good.nutrition,
                    ).model_dump(mode="json")
                    st.session_state["app_view"] = "home"
                    st.rerun()
                if st.button("Delete", key=f"delete_history_{good.good_id}"):
                    confirm_delete_good(good.good_id, good.name)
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
                    _nutrition_inputs()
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
                st.caption("No label saved yet. Scan or attach a photo, or enter the label manually.")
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
                        _nutrition_inputs()
                        st.checkbox("I reviewed the full package label and checked this text.", key="label_review_confirmed")
                        if st.form_submit_button("Save reviewed label", type="primary"):
                            _save_current_label()
                            st.rerun()
        if st.session_state.get("scan_uncertain_fields"):
            st.warning("Some extracted text may be unclear. Review and correct it before use.")
        if st.session_state.get("label_error"):
            st.error(st.session_state["label_error"])

    header("Check a food label")

    for message in st.session_state.messages:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            _show_assessment(message.get("assessment"))
            _show_nutrition(message.get("nutrition"))
    if st.session_state.pop("scroll_chat", False):
        st.html(_SCROLL_TO_BOTTOM, unsafe_allow_javascript=True)
    # Chat bar pinned to the bottom of the page: camera button, then the chat input (+ attaches a
    # photo). The column sizes are overridden in styles.css so the camera column fits its button.
    with st.bottom, st.container(key="chat_bar"):
        camera_col, chat_col = st.columns(
            [1, 20], gap="small", vertical_alignment="center", wrap=False
        )
        with camera_col:
            if st.button(
                "",
                icon=":material/photo_camera:",
                key="camera_open",
                help="Scan a label with the camera. You can also attach a photo with +.",
            ):
                st.session_state["camera_generation"] = (
                    st.session_state.get("camera_generation", 0) + 1
                )
                _camera_dialog()
        with chat_col:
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
        # Show the question straight away, with typing dots while the agent works.
        with st.chat_message("user"):
            st.markdown(prompt)
        with st.chat_message("assistant"):
            st.html(_TYPING_DOTS + _SCROLL_TO_BOTTOM, unsafe_allow_javascript=True)
            pending = explicit_allergy_additions(prompt, selected)
            assessment_data = None
            nutrition_data = None
            if pending:
                st.session_state["pending_allergen_additions"] = [item.value for item in pending]
                response = "I noticed a new allergy. Would you like to add it to the active profile?"
            elif quick := basic_reply(prompt):
                response = quick
            elif not active or not st.session_state.get("label_data"):
                response = "Choose an allergy profile and save a label first, then I can check it."
            else:
                turn = ask(
                    prompt,
                    AllergenProfile(selected_allergens=selected),
                    LabelExtraction.model_validate(st.session_state.label_data),
                    nutrition_limits=active.nutrition_limits,
                )
                response = turn.answer
                if turn.assessment: assessment_data = turn.assessment.model_dump(mode="json")
                if turn.nutrition: nutrition_data = turn.nutrition.model_dump(mode="json")
        st.session_state.messages.append({"role": "assistant", "content": response, "assessment": assessment_data, "nutrition": nutrition_data})
        st.session_state["scroll_chat"] = True
        st.rerun()
    if st.session_state.get("pending_allergen_additions"):
        pending = [AllergenId(value) for value in st.session_state["pending_allergen_additions"]]
        st.warning("Add " + ", ".join(ALLERGENS[item].name_en for item in pending) + " to the active profile?")
        yes, no = st.columns(2)
        with yes:
            if st.button("Yes, add", type="primary", key="yes_add_allergens"):
                if active:
                    merged = list(dict.fromkeys([*selected, *pending]))
                    replacement = StoredAllergyProfile(active.profile_id, active.name, AllergenProfile(selected_allergens=merged), active.preferred_language, active.nutrition_limits)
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
    try:
        nutrition = _reviewed_nutrition()
    except ValidationError as exc:
        st.session_state["label_error"] = "Check the nutrition values: " + exc.errors()[0]["msg"].removeprefix("Value error, ")
        return
    label = LabelExtraction(
        language=st.session_state.get("label_language", "unknown"),
        ingredients_text=ingredients,
        contains_text=st.session_state.get("contains_input", "").strip() or None,
        may_contain_text=st.session_state.get("may_contain_input", "").strip() or None,
        uncertain_fields=[], is_complete=True, human_reviewed=True,
        nutrition=nutrition,
    )
    st.session_state["label_data"] = label.model_dump(mode="json")
    st.session_state.pop("label_error", None)


def _store_good(auth_method: str, user_key: str, store: MongoProfileStore | None, goods: list[StoredGood]) -> None:
    extraction = LabelExtraction.model_validate(st.session_state["label_data"])
    name = st.session_state.get("product_name_input", "").strip() or "Scanned product"
    code = st.session_state.get("product_code_input", "").strip()
    values = dict(name=name, product_code=code, ingredients_text=extraction.ingredients_text or "", contains_text=extraction.contains_text or "", may_contain_text=extraction.may_contain_text or "", language=extraction.language, source=st.session_state.get("active_label_source", "manual entry"), nutrition=extraction.nutrition)
    if auth_method == "guest":
        record = StoredGood(uuid4().hex, saved_at=datetime.now(UTC), **values)
        st.session_state["guest_scanned_goods"] = [*goods, record]
    else:
        assert store is not None
        store.save_scanned_good(user_key, **values)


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


def _show_assessment(data: dict[str, Any] | None) -> None:
    if data is None:
        return
    assessment = RiskAssessment.model_validate(data)
    title, variant = _RESULT_STYLE.get(assessment.state, _RESULT_STYLE["cannot_assess"])
    chips: list[str] = []
    evidence_blocks: list[str] = []
    seen: set[AllergenId] = set()
    for evidence in assessment.evidence:
        if evidence.allergen_id in seen:
            continue
        seen.add(evidence.allergen_id)
        allergen = ALLERGENS[evidence.allergen_id]
        name = f"{allergen.name_en} / {allergen.name_pt}"
        where = _EVIDENCE_WHERE.get(evidence.location, evidence.location)
        kind = evidence.evidence_type.replace("_", " ")
        chips.append(f'<span class="sb-chip">{escape(name)}</span>')
        evidence_blocks.append(
            '<div class="sb-evidence">'
            f'<blockquote class="sb-quote">{_highlight_quote(evidence.quote, allergen)}</blockquote>'
            f'<div class="sb-evidence__meta">{escape(name)} \u00b7 {escape(kind)} \u00b7 '
            f"{escape(where)} \u00b7 Annex II ({escape(evidence.source_version)})</div>"
            "</div>"
        )
    chips_html = f'<div class="sb-result__chips">{"".join(chips)}</div>' if chips else ""
    st.html(
        f'<div class="sb-result sb-result--{variant}" role="status">'
        '<div class="sb-result__head"><span class="sb-result__icon" aria-hidden="true"></span>'
        f"<span>{escape(title)}</span></div>"
        f'<p class="sb-result__text">{escape(assessment.explanation)}</p>'
        f"{chips_html}{''.join(evidence_blocks)}"
        '<div class="sb-result__foot">Always verify against the printed package.</div>'
        "</div>"
    )
