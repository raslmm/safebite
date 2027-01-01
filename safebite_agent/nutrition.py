"""Deterministic per-100 g nutrition comparison. The model never decides these levels."""

from safebite_agent.schemas import (
    NutrientComparison,
    NutrientId,
    NutrientLevel,
    NutritionComparison,
    NutritionFacts,
    NutritionLimits,
    NutritionState,
)

# UK FSA/DHSC front-of-pack "traffic light" criteria for foods, per 100 g.
# (low_max, high_min): value <= low_max is low, value > high_min is high, otherwise medium.
FOP_SOURCE_ID = "uk-fsa-fop-2016"
FOOD_THRESHOLDS: dict[NutrientId, tuple[float, float]] = {
    NutrientId.FAT: (3.0, 17.5),
    NutrientId.SATURATED_FAT: (1.5, 5.0),
    NutrientId.SUGARS: (5.0, 22.5),
    NutrientId.SALT: (0.3, 1.5),
}
# Drinks (per 100 ml) use half the food thresholds.
DRINK_THRESHOLDS: dict[NutrientId, tuple[float, float]] = {
    key: (low / 2, high / 2) for key, (low, high) in FOOD_THRESHOLDS.items()
}

_LIMIT_FIELDS: dict[NutrientId, str] = {
    NutrientId.ENERGY_KCAL: "max_energy_kcal",
    NutrientId.FAT: "max_fat_g",
    NutrientId.SATURATED_FAT: "max_saturated_fat_g",
    NutrientId.SUGARS: "max_sugars_g",
    NutrientId.SALT: "max_salt_g",
}


def _level(value: float, thresholds: tuple[float, float]) -> NutrientLevel:
    low_max, high_min = thresholds
    if value <= low_max:
        return "low"
    if value > high_min:
        return "high"
    return "medium"


def compare_nutrition(
    facts: NutritionFacts | None, limits: NutritionLimits | None
) -> NutritionComparison:
    """Compare reviewed label values with fixed reference levels and the user's own limits."""
    if facts is None or not facts.has_values():
        return NutritionComparison(
            state="no_nutrition_data",
            explanation="No reviewed per-100 g nutrition values are available for this label.",
        )

    thresholds = DRINK_THRESHOLDS if facts.basis == "per_100ml" else FOOD_THRESHOLDS
    rows: list[NutrientComparison] = []
    for nutrient in NutrientId:
        value = getattr(facts, nutrient.value)
        if value is None:
            continue
        limit_field = _LIMIT_FIELDS.get(nutrient)
        limit = getattr(limits, limit_field) if limits and limit_field else None
        rows.append(
            NutrientComparison(
                nutrient=nutrient,
                value=value,
                level=_level(value, thresholds[nutrient]) if nutrient in thresholds else None,
                user_limit=limit,
                over_user_limit=None if limit is None else value > limit,
            )
        )

    state: NutritionState
    over = [row.nutrient.value for row in rows if row.over_user_limit]
    if over:
        state = "over_user_limit"
        explanation = "Above your limit per 100: " + ", ".join(over) + "."
    else:
        state = "within_user_limits" if limits and limits.has_limits() else "no_user_limits"
        explanation = (
            "Within your limits for the values on the label."
            if state == "within_user_limits"
            else "No nutrition limits are set on this profile; showing reference levels only."
        )
    return NutritionComparison(
        state=state,
        basis=facts.basis,
        nutrients=rows,
        explanation=explanation,
        source_id=FOP_SOURCE_ID,
    )
