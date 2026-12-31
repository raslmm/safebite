"""Checks that the European Portuguese interface stays complete and consistent."""

import ast
import re
from pathlib import Path

import pytest

from safebite_agent.agent import _BASIC_REPLIES, ask
from safebite_agent.i18n import _PT, language_from_locale, translate
from safebite_agent.llm import ModelTurn
from safebite_agent.profile_intake import explicit_allergy_additions
from safebite_agent.schemas import AllergenId, AllergenProfile, LabelExtraction

ROOT = Path(__file__).resolve().parents[1]
ERROR_CLASSES = {
    "AccountStoreError",
    "ProfileStoreError",
    "ProductScanError",
    "SafeBiteModelError",
    "MissingAPIKey",
}


def _calls(path: Path) -> list[tuple[str, ast.Call]]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        (node.func.id, node)
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
    ]


def _first_text(call: ast.Call) -> str | None:
    if call.args and isinstance(call.args[0], ast.Constant):
        value = call.args[0].value
        return value if isinstance(value, str) else None
    return None


def test_all_interface_text_is_translated() -> None:
    texts = {_first_text(call) for name, call in _calls(ROOT / "app.py") if name == "t"} - {None}

    assert len(texts) > 80
    assert texts - set(_PT) == set()


def test_all_user_facing_errors_are_translated() -> None:
    texts = {
        _first_text(call)
        for path in (ROOT / "safebite_agent").glob("*.py")
        for name, call in _calls(path)
        if name in ERROR_CLASSES or (path.name == "agent.py" and name == "Turn")
    } - {None}

    # Only used by the hello_ai.py command-line script.
    texts.discard("The model returned an empty reply. Try again.")
    assert len(texts) > 30
    assert texts - set(_PT) == set()


def test_checker_explanations_translate_both_ways() -> None:
    localized = [
        [arg.value for arg in call.args[1:] if isinstance(arg, ast.Constant)]
        for name, call in _calls(ROOT / "safebite_agent" / "allergen_checker.py")
        if name == "_localized"
    ]

    assert localized
    for english, portuguese in localized:
        assert translate(english, "pt") == portuguese
        assert translate(portuguese, "en") == english


def test_quick_replies_have_both_languages() -> None:
    for _, reply in _BASIC_REPLIES:
        assert translate(reply, "pt") in _PT.values()
        assert translate(reply, "en") in _PT


def test_placeholders_match_and_wording_is_european() -> None:
    brazilian = re.compile(
        r"\b(você|alérgeno|alergênico|arquivo|senha|tela|salvar|usuário|cadastr\w*|"
        r"celular|registro|deletar|glúten[- ]free|entre em contato)\b",
        re.IGNORECASE,
    )
    for english, portuguese in _PT.items():
        assert set(re.findall(r"{\w+}", english)) == set(re.findall(r"{\w+}", portuguese))
        assert not brazilian.search(portuguese), portuguese


def test_translate_leaves_other_text_unchanged_and_fills_values() -> None:
    assert translate("O rótulo {indica} leite.", "en") == "O rótulo {indica} leite."
    assert translate("Add {names} to your allergy profile?", "pt", names="Leite").endswith("Leite?")
    assert "503" in translate("Google's service returned 503. Try again shortly.", "pt")
    assert translate("Google's service returned 503. Try again shortly.", "pt").startswith("O ")


@pytest.mark.parametrize(
    ("locale", "expected"), [("pt-PT", "pt"), ("pt", "pt"), ("en-GB", "en"), (None, "en")]
)
def test_language_from_locale(locale: str | None, expected: str) -> None:
    assert language_from_locale(locale) == expected


@pytest.mark.parametrize(("language", "expected"), [("pt", "pt-PT"), ("en", "reply in English")])
def test_chatbot_is_told_which_language_to_use(language: str, expected: str) -> None:
    class Model:
        instruction = ""

        def respond(self, **request: object) -> ModelTurn:
            self.instruction = str(request["system_instruction"])
            return ModelTurn(interaction_id="1", status="completed", text="ok")

    model = Model()
    ask(
        "Check this label",
        AllergenProfile(selected_allergens=[AllergenId.MILK]),
        LabelExtraction(language="en", ingredients_text="milk", is_complete=True),
        language=language,  # type: ignore[arg-type]
        model=model,
    )

    assert expected in model.instruction


@pytest.mark.parametrize(
    ("message", "expected"),
    [
        ("Sou alérgico ao leite", [AllergenId.MILK]),
        ("sou muito alérgica aos ovos", [AllergenId.EGGS]),
        ("Tenho alergia à soja e a amendoins", [AllergenId.PEANUTS, AllergenId.SOYBEANS]),
        ("A minha alergia é a leite", [AllergenId.MILK]),
        ("Não sou alérgico ao leite", []),
        ("Eu não tenho alergia a ovos", []),
        ("Isto tem leite?", []),
    ],
)
def test_portuguese_allergy_statements(message: str, expected: list[AllergenId]) -> None:
    assert explicit_allergy_additions(message, []) == expected
