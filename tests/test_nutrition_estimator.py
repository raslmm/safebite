import json

from safebite_agent.nutrition import compare_nutrition
from safebite_agent.nutrition_estimator import estimate_nutrition, parse_estimate
from safebite_agent.schemas import LabelExtraction

BASE = {
    "can_estimate": True, "basis": "per_100g", "energy_kcal": 500, "fat_g": 25,
    "saturated_fat_g": 12, "carbohydrate_g": 60, "sugars_g": 45, "fibre_g": 3,
    "protein_g": 6, "salt_g": 0.2, "confidence": "low",
}


def test_valid_estimate_is_marked_as_estimate() -> None:
    facts = parse_estimate(json.dumps(BASE))
    assert facts is not None
    assert facts.is_estimate is True
    assert facts.estimate_confidence == "low"
    assert facts.sugars_g == 45


def test_comparison_of_estimate_says_estimated() -> None:
    facts = parse_estimate(json.dumps(BASE))
    result = compare_nutrition(facts, None)
    assert result.estimated is True


def test_impossible_estimate_is_discarded() -> None:
    assert parse_estimate(json.dumps({**BASE, "saturated_fat_g": 30})) is None
    assert parse_estimate(json.dumps({**BASE, "sugars_g": 150})) is None


def test_model_refusal_or_bad_json_gives_no_estimate() -> None:
    assert parse_estimate(json.dumps({**BASE, "can_estimate": False})) is None
    assert parse_estimate("not json") is None
    assert parse_estimate(json.dumps({**BASE, "extra": 1})) is None


def test_all_null_values_give_no_estimate() -> None:
    nulls = {k: (None if k.endswith(("_g", "_kcal")) else v) for k, v in BASE.items()}
    assert parse_estimate(json.dumps(nulls)) is None


def test_unsupported_label_is_not_sent_to_model() -> None:
    label = LabelExtraction(language="unsupported", ingredients_text="x", is_complete=True)
    assert estimate_nutrition(label) is None
    empty = LabelExtraction(language="en", ingredients_text="  ", is_complete=True)
    assert estimate_nutrition(empty) is None
