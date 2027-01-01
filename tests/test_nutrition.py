"""Offline tests for the deterministic nutrition comparison and its tool."""

import pytest
from pydantic import ValidationError

from safebite_agent.nutrition import compare_nutrition
from safebite_agent.schemas import (
    AllergenId,
    AllergenProfile,
    LabelExtraction,
    NutrientId,
    NutritionFacts,
    NutritionLimits,
)
from safebite_agent.tools import TOOL_DECLARATIONS, run_tool

BISCUIT = NutritionFacts(energy_kcal=480, fat_g=20, saturated_fat_g=9, sugars_g=30, salt_g=0.2)


def levels(result):  # type: ignore[no-untyped-def]
    return {row.nutrient: row.level for row in result.nutrients}


def test_reference_levels_follow_food_thresholds() -> None:
    result = compare_nutrition(BISCUIT, None)
    assert result.state == "no_user_limits"
    assert levels(result)[NutrientId.FAT] == "high"
    assert levels(result)[NutrientId.SUGARS] == "high"
    assert levels(result)[NutrientId.SALT] == "low"
    assert levels(result)[NutrientId.ENERGY_KCAL] is None


def test_boundary_values() -> None:
    result = compare_nutrition(NutritionFacts(fat_g=3.0, sugars_g=22.5, salt_g=1.51), None)
    assert levels(result) == {
        NutrientId.FAT: "low",
        NutrientId.SUGARS: "medium",
        NutrientId.SALT: "high",
    }


def test_drinks_use_half_thresholds() -> None:
    result = compare_nutrition(NutritionFacts(basis="per_100ml", sugars_g=12), None)
    assert levels(result)[NutrientId.SUGARS] == "high"


def test_user_limits_flag_only_exceeded_values() -> None:
    result = compare_nutrition(BISCUIT, NutritionLimits(max_sugars_g=10, max_salt_g=1))
    assert result.state == "over_user_limit"
    over = {row.nutrient for row in result.nutrients if row.over_user_limit}
    assert over == {NutrientId.SUGARS}


def test_missing_table_cannot_be_compared() -> None:
    assert compare_nutrition(None, None).state == "no_nutrition_data"
    assert compare_nutrition(NutritionFacts(), None).state == "no_nutrition_data"


def test_impossible_label_values_are_rejected() -> None:
    with pytest.raises(ValidationError):
        NutritionFacts(fat_g=5, saturated_fat_g=8)
    with pytest.raises(ValidationError):
        NutritionFacts(sugars_g=120)


def test_gateway_runs_compare_nutrition_with_app_supplied_limits() -> None:
    label = LabelExtraction(
        language="en", ingredients_text="Flour, sugar", is_complete=True, nutrition=BISCUIT
    )
    result = run_tool(
        "compare_nutrition",
        {},
        active_profile=AllergenProfile(selected_allergens=[AllergenId.MILK]),
        reviewed_label=label,
        nutrition_limits=NutritionLimits(max_sugars_g=10),
    )
    assert result.outcome == "ok"
    assert result.assessment is None
    assert result.nutrition is not None and result.nutrition.state == "over_user_limit"


def test_gateway_rejects_model_supplied_nutrition_values() -> None:
    result = run_tool(
        "compare_nutrition",
        {"sugars_g": 0},
        active_profile=AllergenProfile(selected_allergens=[AllergenId.MILK]),
        reviewed_label=LabelExtraction(language="en", ingredients_text="x", is_complete=True),
    )
    assert result.outcome == "error"
    assert result.nutrition is None


def test_compare_nutrition_is_declared_without_arguments() -> None:
    declaration = next(d for d in TOOL_DECLARATIONS if d["name"] == "compare_nutrition")
    assert declaration["parameters"]["properties"] == {}
