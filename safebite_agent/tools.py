"""Tool declarations and the single Python dispatch gateway."""

from typing import Any

from pydantic import BaseModel, ConfigDict, ValidationError

from safebite_agent.allergen_checker import check_label
from safebite_agent.nutrition import compare_nutrition
from safebite_agent.schemas import (
    AllergenProfile,
    LabelExtraction,
    NutritionLimits,
    ToolResult,
)

CHECK_LABEL_NAME = "check_label"
COMPARE_NUTRITION_NAME = "compare_nutrition"


class NoArguments(BaseModel):
    """Tools take no model-controlled data; app state supplies profile, limits and label."""

    model_config = ConfigDict(extra="forbid")


CheckLabelArguments = NoArguments

TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": CHECK_LABEL_NAME,
        "description": (
            "Check the active user's reviewed label text against their selected allergens. "
            "Call this when the user asks whether the provided label matches their profile. "
            "The application supplies the profile and label; do not request or invent arguments."
        ),
        "parameters": NoArguments.model_json_schema(),
    },
    {
        "type": "function",
        "name": COMPARE_NUTRITION_NAME,
        "description": (
            "Compare the reviewed label's per-100 g nutrition values with reference levels and "
            "the active profile's nutrition limits. Call this when the user asks about nutrition, "
            "calories, sugar, fat or salt, or asks whether a product fits their preferences. "
            "The application supplies the values and limits; do not request or invent arguments."
        ),
        "parameters": NoArguments.model_json_schema(),
    },
]

TOOL_HANDLERS: dict[str, type[BaseModel]] = {
    CHECK_LABEL_NAME: NoArguments,
    COMPARE_NUTRITION_NAME: NoArguments,
}


def run_tool(
    name: str,
    arguments: Any,
    *,
    active_profile: AllergenProfile,
    reviewed_label: LabelExtraction,
    nutrition_limits: NutritionLimits | None = None,
) -> ToolResult:
    """Validate and dispatch one model-requested tool through the allowlisted gateway."""
    handler = TOOL_HANDLERS.get(name)
    if handler is None:
        return ToolResult(outcome="error", message="That tool is not available.")

    try:
        handler.model_validate(arguments)
    except (TypeError, ValueError, ValidationError):
        return ToolResult(outcome="error", message="The tool request had invalid arguments.")

    if name == COMPARE_NUTRITION_NAME:
        comparison = compare_nutrition(reviewed_label.nutrition, nutrition_limits)
        return ToolResult(
            outcome="needs_input" if comparison.state == "no_nutrition_data" else "ok",
            message=comparison.explanation,
            nutrition=comparison,
        )

    assessment = check_label(active_profile, reviewed_label)
    return ToolResult(
        outcome="needs_input" if assessment.state == "cannot_assess" else "ok",
        message=assessment.explanation,
        assessment=assessment,
    )
