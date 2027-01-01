"""Offline tests for the site language: translation coverage and the chatbot's reply language."""

import ast
import string
from pathlib import Path

import pytest

from safebite_agent.agent import ask, basic_reply
from safebite_agent.llm import FunctionCall, ModelTurn
from safebite_agent.profile_intake import explicit_allergy_additions
from safebite_agent.schemas import AllergenId, AllergenProfile, LabelExtraction
from safebite_app import app_ui, pt_version

ROOT = Path(__file__).resolve().parent.parent
ERROR_CLASSES = {
    "AccountStoreError", "ProfileStoreError", "ProductScanError", "SafeBiteModelError",
    "MissingAPIKey",
}


def _strings(node: ast.AST) -> set[str]:
    """Return the string(s) an argument can be: a literal, an f-string, or an if/else of those."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return {node.value}
    if isinstance(node, ast.IfExp):
        return _strings(node.body) | _strings(node.orelse)
    if isinstance(node, ast.JoinedStr):
        return {
            "".join(
                part.value if isinstance(part, ast.Constant) else "{status}"
                for part in node.values
            )
        }
    return set()


def _used_strings() -> set[str]:
    used: set[str] = set()
    for path in [*ROOT.glob("safebite_app/*.py"), *ROOT.glob("safebite_agent/*.py")]:
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name) or not node.args:
                continue
            is_ui = node.func.id == "t" and path.name != "pt_version.py"
            is_agent_error = (
                node.func.id == "Turn"
                and len(node.args) > 1
                and _strings(node.args[1]) & {"error", "round_limit"}
            )
            is_error = node.func.id in ERROR_CLASSES
            if is_ui or is_agent_error or is_error:
                used |= _strings(node.args[0])
    used |= {label for _, label, _ in app_ui._NAV_ITEMS}
    used |= {band[1] for band in app_ui._BMI_BANDS} | set(app_ui._ACTIVITY_LEVELS)
    used |= {title for title, _ in app_ui._RESULT_STYLE.values()} | set(app_ui._EVIDENCE_WHERE.values())
    return used


# Raised only by the hello_ai.py command-line check, never shown on the site.
CLI_ONLY = {
    "The model did not complete its reply (status: {status}).",
    "The model returned an empty reply. Try again.",
}


def test_every_site_string_has_a_portuguese_translation() -> None:
    used = _used_strings()

    assert len(used) > 150
    assert sorted(used - set(pt_version._PT) - CLI_ONLY) == []


def test_translations_keep_the_same_placeholders() -> None:
    def fields(text: str) -> set[str | None]:
        return {name for _, name, _, _ in string.Formatter().parse(text) if name}

    assert [en for en, pt in pt_version._PT.items() if fields(en) != fields(pt)] == []


def test_error_with_http_status_is_translated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pt_version, "current_language", lambda: "pt")

    assert pt_version.t_error("Google's service returned 503. Try again shortly.") == (
        "O serviço da Google devolveu o erro 503. Tente novamente dentro de momentos."
    )


def test_basic_reply_uses_the_site_language() -> None:
    assert str(basic_reply("hello", "pt")).startswith("Olá")
    assert str(basic_reply("olá", "en")).startswith("Hi")
    assert str(basic_reply("olá")).startswith("Olá")


class _Model:
    def __init__(self) -> None:
        self.requests: list[dict[str, object]] = []

    def respond(self, **request: object) -> ModelTurn:
        self.requests.append(request)
        if len(self.requests) == 1:
            return ModelTurn("1", "requires_action", "", (FunctionCall("c", "check_label", {}),))
        return ModelTurn("2", "completed", "ok")


@pytest.mark.parametrize(
    ("language", "instruction", "explanation"),
    [
        ("pt", "European Portuguese", "Foi encontrado um alergénio"),
        ("en", "reply in English", "A selected allergen matched"),
    ],
)
def test_chatbot_and_assessment_use_the_site_language(
    language: str, instruction: str, explanation: str
) -> None:
    # The label is in the other language, to prove it does not decide the reply language.
    label = LabelExtraction(
        language="en" if language == "pt" else "pt",
        ingredients_text="peanuts, amendoins",
        is_complete=True,
    )
    model = _Model()

    turn = ask(
        "?", AllergenProfile(selected_allergens=[AllergenId.PEANUTS]), label,
        language=language, model=model,
    )

    assert all(instruction in str(request["system_instruction"]) for request in model.requests)
    assert turn.assessment is not None
    assert turn.assessment.state == "risk_found"
    assert turn.assessment.explanation.startswith(explanation)


def test_portuguese_allergy_statements() -> None:
    assert explicit_allergy_additions("Sou alérgica ao leite", []) == [AllergenId.MILK]
    assert explicit_allergy_additions("tenho alergia à soja", []) == [AllergenId.SOYBEANS]
    assert explicit_allergy_additions("Não sou alérgico a leite", []) == []
