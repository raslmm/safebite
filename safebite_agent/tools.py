"""Validated tools and the single Python dispatch gateway."""

from dataclasses import dataclass, field
from typing import Any, Literal, cast
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError

from safebite_agent.allergen_checker import check_label
from safebite_agent.product_scanner import ProductScan, ProductScanError, extract_label_from_image
from safebite_agent.profile_store import StoredAllergyProfile, StoredGood
from safebite_agent.schemas import (
    AllergenId,
    AllergenProfile,
    LabelExtraction,
    RiskState,
    ToolResult,
)

CHECK_LABEL_NAME = "check_label"
EXTRACT_LABEL_NAME = "extract_label"
MANAGE_PROFILE_NAME = "manage_profile"
SELECT_LABEL_NAME = "select_label"

ProfileOperation = Literal[
    "list",
    "select",
    "create",
    "rename",
    "add_allergens",
    "remove_allergens",
    "delete",
]


@dataclass(frozen=True)
class ProfileChangeRequest:
    """A destructive profile change waiting for a human click in the UI."""

    operation: Literal["remove_allergens", "delete"]
    profile_id: str
    profile_name: str
    allergens: tuple[AllergenId, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "operation": self.operation,
            "profile_id": self.profile_id,
            "profile_name": self.profile_name,
            "allergens": [item.value for item in self.allergens],
        }

    @classmethod
    def from_dict(cls, value: dict[str, object]) -> "ProfileChangeRequest":
        operation = str(value.get("operation", ""))
        if operation not in {"remove_allergens", "delete"}:
            raise ValueError("That profile change is not available.")
        raw_allergens = value.get("allergens", [])
        if not isinstance(raw_allergens, list):
            raise TypeError("The requested allergens are invalid.")
        return cls(
            operation=operation,  # type: ignore[arg-type]
            profile_id=str(value.get("profile_id", "")),
            profile_name=str(value.get("profile_name", "")),
            allergens=tuple(AllergenId(item) for item in raw_allergens),
        )


@dataclass
class ToolContext:
    """Application-owned state made available to the model through safe tools."""

    active_profile: AllergenProfile
    reviewed_label: LabelExtraction | None = None
    profiles: list[StoredAllergyProfile] = field(default_factory=list)
    active_profile_id: str | None = None
    pending_image_bytes: bytes | None = None
    extracted_scan: ProductScan | None = None
    pending_profile_change: ProfileChangeRequest | None = None
    saved_goods: list[StoredGood] = field(default_factory=list)
    selected_good_id: str | None = None


class CheckLabelArguments(BaseModel):
    """This tool takes no model-controlled data; app state supplies profile and label."""

    model_config = ConfigDict(extra="forbid")


class ExtractLabelArguments(BaseModel):
    """The app supplies the pending image; the model cannot replace it."""

    model_config = ConfigDict(extra="forbid")


class ManageProfileArguments(BaseModel):
    """Arguments for profile reads and explicitly requested profile changes."""

    model_config = ConfigDict(extra="forbid")

    operation: ProfileOperation
    profile: str = ""
    name: str = ""
    allergens: list[AllergenId] = Field(default_factory=list)
    preferred_language: Literal["en", "pt"] = "en"


class SelectLabelArguments(BaseModel):
    """Select one saved, reviewed label for the current check."""

    model_config = ConfigDict(extra="forbid")

    reference: str = "last"


TOOL_DECLARATIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "name": CHECK_LABEL_NAME,
        "description": (
            "Check the active user's reviewed label text against their selected allergens. "
            "Call this when the user asks whether the provided label matches their profile. "
            "The application supplies the profile and label; do not request or invent arguments."
        ),
        "parameters": CheckLabelArguments.model_json_schema(),
    },
    {
        "type": "function",
        "name": EXTRACT_LABEL_NAME,
        "description": (
            "Read the pending food-label photo supplied by the application. Use this when the "
            "user attaches or captures a label image. The result must be reviewed by the user "
            "before it is checked. Do not invent missing text."
        ),
        "parameters": ExtractLabelArguments.model_json_schema(),
    },
    {
        "type": "function",
        "name": MANAGE_PROFILE_NAME,
        "description": (
            "List, select, create, rename, or update the user's allergy profiles. Use profile "
            "numbers or names from the application context and allergen IDs from the 14-group "
            "catalog. The application validates every change. Removal and deletion require a "
            "separate confirmation click."
        ),
        "parameters": ManageProfileArguments.model_json_schema(),
    },
    {
        "type": "function",
        "name": SELECT_LABEL_NAME,
        "description": (
            "Select a saved reviewed label before checking it. Use the saved item's name, its "
            "number, 'last', or 'current'. If the user says only 'check' and no label is active, "
            "select the most recent saved item."
        ),
        "parameters": SelectLabelArguments.model_json_schema(),
    },
]

TOOL_HANDLERS: dict[str, type[BaseModel]] = {
    CHECK_LABEL_NAME: CheckLabelArguments,
    EXTRACT_LABEL_NAME: ExtractLabelArguments,
    MANAGE_PROFILE_NAME: ManageProfileArguments,
    SELECT_LABEL_NAME: SelectLabelArguments,
}


def _profile_ref(
    reference: str,
    profiles: list[StoredAllergyProfile],
    active_id: str | None,
) -> StoredAllergyProfile | None:
    value = reference.strip()
    if not value and active_id:
        value = active_id
    lowered = value.casefold().removeprefix("profile ").strip()
    if lowered.isdigit():
        index = int(lowered) - 1
        if 0 <= index < len(profiles):
            return profiles[index]
    for profile in profiles:
        if profile.profile_id == value or profile.name.casefold() == lowered:
            return profile
    return None


def _profile_summary(
    profiles: list[StoredAllergyProfile], active_id: str | None
) -> list[dict[str, object]]:
    return [
        {
            "number": index,
            "name": profile.name,
            "allergens": [item.value for item in profile.allergens.selected_allergens],
            "active": profile.profile_id == active_id,
        }
        for index, profile in enumerate(profiles, start=1)
    ]


def apply_profile_change(
    profiles: list[StoredAllergyProfile],
    active_id: str | None,
    request: ProfileChangeRequest,
) -> tuple[list[StoredAllergyProfile], str | None]:
    """Apply a previously confirmed destructive change in application code."""

    target = next((profile for profile in profiles if profile.profile_id == request.profile_id), None)
    if target is None:
        raise ValueError("That profile no longer exists.")
    if request.operation == "remove_allergens":
        remaining = [
            item for item in target.allergens.selected_allergens if item not in request.allergens
        ]
        if not remaining:
            raise ValueError("A profile must keep at least one allergen.")
        updated = StoredAllergyProfile(
            target.profile_id,
            target.name,
            AllergenProfile(selected_allergens=remaining),
            target.preferred_language,
        )
        return [
            updated if item.profile_id == target.profile_id else item for item in profiles
        ], active_id

    updated_profiles = [item for item in profiles if item.profile_id != target.profile_id]
    next_active = (
        active_id
        if active_id != target.profile_id
        else (updated_profiles[0].profile_id if updated_profiles else None)
    )
    return updated_profiles, next_active


def _manage_profile(arguments: ManageProfileArguments, context: ToolContext) -> ToolResult:
    operation = arguments.operation
    if operation == "list":
        return ToolResult(
            outcome="ok",
            message="Here are the available allergy profiles.",
            data={"profiles": _profile_summary(context.profiles, context.active_profile_id)},
        )

    if operation == "create":
        name = arguments.name.strip()
        if not name or len(name) > 80:
            return ToolResult(
                outcome="error",
                message="A profile name between 1 and 80 characters is required.",
            )
        if not arguments.allergens:
            return ToolResult(
                outcome="error", message="Choose at least one allergen for the new profile."
            )
        if any(item.name.casefold() == name.casefold() for item in context.profiles):
            return ToolResult(outcome="error", message="A profile with that name already exists.")
        created = StoredAllergyProfile(
            uuid4().hex,
            name,
            AllergenProfile(selected_allergens=arguments.allergens),
            arguments.preferred_language,
        )
        context.profiles = [*context.profiles, created]
        context.active_profile_id = created.profile_id
        context.active_profile = created.allergens
        return ToolResult(
            outcome="ok",
            message=f'Created and selected the profile "{created.name}".',
            data={"profiles": _profile_summary(context.profiles, context.active_profile_id)},
        )

    target = _profile_ref(arguments.profile, context.profiles, context.active_profile_id)
    if target is None:
        return ToolResult(outcome="error", message="I could not find that allergy profile.")

    if operation == "select":
        context.active_profile_id = target.profile_id
        context.active_profile = target.allergens
        return ToolResult(outcome="ok", message=f'Selected the profile "{target.name}".')

    if operation == "rename":
        name = arguments.name.strip()
        if not name or len(name) > 80:
            return ToolResult(
                outcome="error",
                message="A profile name between 1 and 80 characters is required.",
            )
        if any(
            item.profile_id != target.profile_id and item.name.casefold() == name.casefold()
            for item in context.profiles
        ):
            return ToolResult(outcome="error", message="A profile with that name already exists.")
        renamed = StoredAllergyProfile(
            target.profile_id, name, target.allergens, target.preferred_language
        )
        context.profiles = [
            renamed if item.profile_id == target.profile_id else item for item in context.profiles
        ]
        return ToolResult(outcome="ok", message=f'Renamed the profile to "{name}".')

    if operation in {"add_allergens", "remove_allergens"}:
        if not arguments.allergens:
            return ToolResult(
                outcome="error", message="Choose at least one allergen for this change."
            )
        if operation == "remove_allergens":
            context.pending_profile_change = ProfileChangeRequest(
                operation="remove_allergens",
                profile_id=target.profile_id,
                profile_name=target.name,
                allergens=tuple(arguments.allergens),
            )
            return ToolResult(
                outcome="needs_input",
                message=f'Please confirm removing the requested allergens from "{target.name}".',
            )
        merged = list(dict.fromkeys([*target.allergens.selected_allergens, *arguments.allergens]))
        updated = StoredAllergyProfile(
            target.profile_id,
            target.name,
            AllergenProfile(selected_allergens=merged),
            target.preferred_language,
        )
        context.profiles = [
            updated if item.profile_id == target.profile_id else item for item in context.profiles
        ]
        if context.active_profile_id == target.profile_id:
            context.active_profile = updated.allergens
        return ToolResult(outcome="ok", message=f'Updated the profile "{target.name}".')

    context.pending_profile_change = ProfileChangeRequest(
        operation="delete",
        profile_id=target.profile_id,
        profile_name=target.name,
    )
    return ToolResult(
        outcome="needs_input",
        message=f'Please confirm deleting the profile "{target.name}".',
    )


def _extract_label(context: ToolContext) -> ToolResult:
    if not context.pending_image_bytes:
        return ToolResult(
            outcome="needs_input", message="Attach or capture a food-label photo first."
        )
    try:
        scan = extract_label_from_image(context.pending_image_bytes)
    except ProductScanError as error:
        return ToolResult(outcome="error", message=str(error))
    ingredients = scan.ingredients_text_en.strip() or scan.ingredients_text_pt.strip()
    language = cast(
        Literal["pt", "en", "unsupported", "unknown"],
        (
        "en"
        if scan.ingredients_text_en.strip()
        else ("pt" if scan.ingredients_text_pt.strip() else "unsupported")
        ),
    )
    valid_fields = {"language", "ingredients_text", "contains_text", "may_contain_text"}
    uncertain_fields = cast(
        list[Literal["language", "ingredients_text", "contains_text", "may_contain_text"]],
        [item for item in scan.uncertain_fields if item in valid_fields],
    )
    label = LabelExtraction(
        language=language,
        ingredients_text=ingredients or None,
        contains_text=scan.contains_text_en.strip() or scan.contains_text_pt.strip() or None,
        may_contain_text=scan.may_contain_text_en.strip()
        or scan.may_contain_text_pt.strip()
        or None,
        uncertain_fields=uncertain_fields,
        is_complete=bool(ingredients),
        human_reviewed=False,
    )
    context.reviewed_label = label
    context.extracted_scan = scan
    context.pending_image_bytes = None
    return ToolResult(
        outcome="ok",
        message="The label text was extracted. The user must review it before assessment.",
        data={"label": label.model_dump(mode="json")},
    )


def _select_label(arguments: SelectLabelArguments, context: ToolContext) -> ToolResult:
    if not context.saved_goods:
        return ToolResult(outcome="needs_input", message="There are no saved labels to check yet.")
    reference = arguments.reference.strip().casefold()
    normalized = reference.removeprefix("item ").removeprefix("label ").removeprefix("scan ").strip()
    target: StoredGood | None = None
    if normalized in {"", "last", "latest", "most recent", "current"}:
        target = context.saved_goods[0]
    elif normalized.isdigit():
        index = int(normalized) - 1
        if 0 <= index < len(context.saved_goods):
            target = context.saved_goods[index]
    else:
        exact = [item for item in context.saved_goods if item.name.casefold() == normalized]
        partial = [item for item in context.saved_goods if normalized in item.name.casefold()]
        target = (exact or partial)[0] if exact or partial else None
    if target is None:
        names = ", ".join(item.name for item in context.saved_goods[:5])
        return ToolResult(
            outcome="needs_input",
            message=f'I could not find that saved label. Available items include: {names}.',
        )
    label_language = cast(
        Literal["pt", "en", "unsupported", "unknown"],
        target.language if target.language in {"en", "pt"} else "unknown",
    )
    context.reviewed_label = LabelExtraction(
        language=label_language,
        ingredients_text=target.ingredients_text or None,
        contains_text=target.contains_text or None,
        may_contain_text=target.may_contain_text or None,
        uncertain_fields=[],
        is_complete=bool(target.ingredients_text.strip()),
        human_reviewed=True,
    )
    context.selected_good_id = target.good_id
    return ToolResult(
        outcome="ok",
        message=f'Selected the saved label "{target.name}".',
        data={"selected_good_id": target.good_id, "selected_name": target.name},
    )


def run_tool(
    name: str,
    arguments: Any,
    *,
    active_profile: AllergenProfile,
    reviewed_label: LabelExtraction | None,
    language: Literal["en", "pt"] | None = None,
    context: ToolContext | None = None,
) -> ToolResult:
    """Validate and dispatch one model-requested tool through the allowlisted gateway."""
    context = context or ToolContext(active_profile=active_profile, reviewed_label=reviewed_label)
    handler = TOOL_HANDLERS.get(name)
    if handler is None:
        return ToolResult(outcome="error", message="That tool is not available.")

    try:
        handler.model_validate(arguments)
    except (TypeError, ValueError, ValidationError):
        return ToolResult(outcome="error", message="The tool request had invalid arguments.")

    if name == EXTRACT_LABEL_NAME:
        return _extract_label(context)
    if name == MANAGE_PROFILE_NAME:
        return _manage_profile(ManageProfileArguments.model_validate(arguments), context)
    if name == SELECT_LABEL_NAME:
        return _select_label(SelectLabelArguments.model_validate(arguments), context)
    if context.reviewed_label is None:
        return ToolResult(
            outcome="needs_input", message="Add and review a food label before checking it."
        )
    assessment = check_label(context.active_profile, context.reviewed_label, language=language)
    outcome: RiskState = assessment.state
    return ToolResult(
        outcome="needs_input" if outcome == "cannot_assess" else "ok",
        message=assessment.explanation,
        assessment=assessment,
    )
