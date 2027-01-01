"""Offline tests for the SafeBite tool gateway and bounded agent loop."""

from datetime import UTC, datetime
from typing import Any

from safebite_agent.agent import ask
from safebite_agent.llm import FunctionCall, ModelTurn
from safebite_agent.product_scanner import ProductScan
from safebite_agent.profile_store import StoredAllergyProfile, StoredGood
from safebite_agent.schemas import AllergenId, AllergenProfile, LabelExtraction
from safebite_agent.tools import (
    TOOL_DECLARATIONS,
    ProfileChangeRequest,
    ToolContext,
    apply_profile_change,
    run_tool,
)


def sample_profile() -> AllergenProfile:
    return AllergenProfile(selected_allergens=[AllergenId.PEANUTS])


def sample_label() -> LabelExtraction:
    return LabelExtraction(language="en", ingredients_text="Sugar, peanuts", is_complete=True)


class ScriptedModel:
    def __init__(self, *responses: ModelTurn) -> None:
        self.responses = list(responses)
        self.requests: list[dict[str, Any]] = []

    def respond(self, **request: Any) -> ModelTurn:
        self.requests.append(request)
        return self.responses.pop(0)


def test_gateway_runs_only_registered_tool_and_uses_active_profile() -> None:
    result = run_tool(
        "check_label", {}, active_profile=sample_profile(), reviewed_label=sample_label()
    )

    assert result.outcome == "ok"
    assert result.assessment is not None
    assert result.assessment.state == "risk_found"


def test_gateway_rejects_extra_model_arguments() -> None:
    result = run_tool(
        "check_label",
        {"selected_allergens": ["milk"], "ingredients_text": "milk"},
        active_profile=sample_profile(),
        reviewed_label=sample_label(),
    )

    assert result.outcome == "error"
    assert result.assessment is None


def test_gateway_rejects_unknown_tool() -> None:
    result = run_tool(
        "delete_scan", {}, active_profile=sample_profile(), reviewed_label=sample_label()
    )

    assert result.outcome == "error"
    assert result.assessment is None


def test_tool_schema_has_no_model_controlled_arguments() -> None:
    declaration = TOOL_DECLARATIONS[0]

    assert declaration["name"] == "check_label"
    assert declaration["parameters"]["properties"] == {}
    assert declaration["parameters"]["additionalProperties"] is False


def test_agent_runs_checker_then_returns_model_answer_and_assessment() -> None:
    model = ScriptedModel(
        ModelTurn(
            interaction_id="interaction-1",
            status="requires_action",
            text="",
            function_calls=(FunctionCall("call-1", "check_label", {}),),
        ),
        ModelTurn(
            interaction_id="interaction-2",
            status="completed",
            text="The label lists peanuts, which match your selected allergen.",
        ),
    )

    turn = ask("Check this label", sample_profile(), sample_label(), model=model)

    assert turn.outcome == "answered"
    assert turn.answer.startswith("The label lists peanuts")
    assert turn.assessment is not None
    assert turn.assessment.state == "risk_found"
    assert len(turn.tool_results) == 1
    assert model.requests[0]["message"] is not None
    assert model.requests[1]["previous_interaction_id"] == "interaction-1"
    assert model.requests[1]["function_results"][0]["call_id"] == "call-1"


def test_agent_caps_repeated_tool_calls() -> None:
    call_response = ModelTurn(
        interaction_id="interaction",
        status="requires_action",
        text="",
        function_calls=(FunctionCall("call", "check_label", {}),),
    )
    model = ScriptedModel(call_response, call_response, call_response)

    turn = ask("Check this label", sample_profile(), sample_label(), model=model, max_rounds=2)

    assert turn.outcome == "round_limit"
    assert len(turn.tool_results) == 2
    assert len(model.requests) == 2


def profile_set() -> list[StoredAllergyProfile]:
    return [
        StoredAllergyProfile(
            "profile-1",
            "Family",
            AllergenProfile(selected_allergens=[AllergenId.MILK]),
            "en",
        )
    ]


def test_manage_profile_adds_allergen_by_profile_number() -> None:
    profiles = profile_set()
    context = ToolContext(
        active_profile=profiles[0].allergens,
        profiles=profiles,
        active_profile_id="profile-1",
    )

    result = run_tool(
        "manage_profile",
        {"operation": "add_allergens", "profile": "profile 1", "allergens": ["peanuts"]},
        active_profile=context.active_profile,
        reviewed_label=None,
        context=context,
    )

    assert result.outcome == "ok"
    assert context.active_profile.selected_allergens == [AllergenId.MILK, AllergenId.PEANUTS]


def test_manage_profile_creates_and_selects_profile() -> None:
    context = ToolContext(active_profile=AllergenProfile(selected_allergens=[]), profiles=[])

    result = run_tool(
        "manage_profile",
        {
            "operation": "create",
            "name": "School",
            "allergens": ["milk", "fish"],
            "preferred_language": "pt",
        },
        active_profile=context.active_profile,
        reviewed_label=None,
        context=context,
    )

    assert result.outcome == "ok"
    assert len(context.profiles) == 1
    assert context.active_profile_id == context.profiles[0].profile_id
    assert context.profiles[0].preferred_language == "pt"


def test_manage_profile_removal_waits_for_confirmation() -> None:
    profiles = profile_set()
    context = ToolContext(
        active_profile=profiles[0].allergens,
        profiles=profiles,
        active_profile_id="profile-1",
    )

    result = run_tool(
        "manage_profile",
        {"operation": "remove_allergens", "profile": "1", "allergens": ["milk"]},
        active_profile=context.active_profile,
        reviewed_label=None,
        context=context,
    )

    assert result.outcome == "needs_input"
    assert context.pending_profile_change is not None
    assert context.profiles == profiles


def test_confirmed_profile_deletion_is_applied_by_application_code() -> None:
    profiles = profile_set()
    request = ProfileChangeRequest("delete", "profile-1", "Family")

    updated, active_id = apply_profile_change(profiles, "profile-1", request)

    assert updated == []
    assert active_id is None


def test_extract_label_tool_uses_application_image_and_requires_review(monkeypatch: Any) -> None:
    scan = ProductScan(
        product_name="Test bar",
        product_code="123",
        ingredients_text_en="Sugar, peanuts",
        ingredients_text_pt="Açúcar, amendoins",
        contains_text_en="Contains peanuts",
        contains_text_pt="Contém amendoins",
        may_contain_text_en="",
        may_contain_text_pt="",
        uncertain_fields=[],
    )
    monkeypatch.setattr("safebite_agent.tools.extract_label_from_image", lambda _: scan)
    context = ToolContext(
        active_profile=sample_profile(),
        pending_image_bytes=b"image",
    )

    result = run_tool(
        "extract_label",
        {},
        active_profile=context.active_profile,
        reviewed_label=None,
        context=context,
    )

    assert result.outcome == "ok"
    assert context.reviewed_label is not None
    assert context.reviewed_label.human_reviewed is False
    assert context.reviewed_label.language == "en"
    assert context.pending_image_bytes is None


def test_select_label_tool_resolves_last_saved_item() -> None:
    goods = [
        StoredGood(
            "new",
            "Saved Product 2",
            "",
            "Sugar, peanuts",
            "",
            "",
            "en",
            "photo scan",
            datetime.now(UTC),
        ),
        StoredGood(
            "old",
            "Saved Product 1",
            "",
            "Sugar, milk",
            "",
            "",
            "en",
            "photo scan",
            datetime.now(UTC),
        ),
    ]
    context = ToolContext(active_profile=sample_profile(), saved_goods=goods)

    result = run_tool(
        "select_label",
        {"reference": "last"},
        active_profile=context.active_profile,
        reviewed_label=None,
        context=context,
    )

    assert result.outcome == "ok"
    assert context.selected_good_id == "new"
    assert context.reviewed_label is not None
    assert context.reviewed_label.ingredients_text == "Sugar, peanuts"
