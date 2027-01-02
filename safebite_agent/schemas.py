"""Typed data contracts shared by the SafeBite application and agent."""

from enum import StrEnum
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class Contract(BaseModel):
    """Base contract: reject undeclared fields and preserve source text exactly."""

    model_config = ConfigDict(extra="forbid")


class NutrientId(StrEnum):
    ENERGY_KCAL = "energy_kcal"
    FAT = "fat_g"
    SATURATED_FAT = "saturated_fat_g"
    CARBOHYDRATE = "carbohydrate_g"
    SUGARS = "sugars_g"
    FIBRE = "fibre_g"
    PROTEIN = "protein_g"
    SALT = "salt_g"


NutritionBasis = Literal["per_100g", "per_100ml"]


class NutritionFacts(Contract):
    """Per-100 g (or 100 ml) values. ``is_estimate`` marks AI estimates made from ingredients."""

    basis: NutritionBasis = "per_100g"
    is_estimate: bool = False
    estimate_confidence: Literal["low", "medium", "high"] | None = None
    energy_kcal: float | None = Field(default=None, ge=0, le=900)
    fat_g: float | None = Field(default=None, ge=0, le=100)
    saturated_fat_g: float | None = Field(default=None, ge=0, le=100)
    carbohydrate_g: float | None = Field(default=None, ge=0, le=100)
    sugars_g: float | None = Field(default=None, ge=0, le=100)
    fibre_g: float | None = Field(default=None, ge=0, le=100)
    protein_g: float | None = Field(default=None, ge=0, le=100)
    salt_g: float | None = Field(default=None, ge=0, le=100)

    @model_validator(mode="after")
    def parts_do_not_exceed_totals(self) -> "NutritionFacts":
        if None not in (self.fat_g, self.saturated_fat_g) and self.saturated_fat_g > self.fat_g:  # type: ignore[operator]
            raise ValueError("Saturated fat cannot be higher than total fat.")
        if None not in (self.carbohydrate_g, self.sugars_g) and self.sugars_g > self.carbohydrate_g:  # type: ignore[operator]
            raise ValueError("Sugars cannot be higher than total carbohydrate.")
        return self

    def has_values(self) -> bool:
        return any(getattr(self, n.value) is not None for n in NutrientId)


class NutritionLimits(Contract):
    """The user's own per-100 g upper limits, stored on an allergy profile."""

    max_energy_kcal: float | None = Field(default=None, gt=0)
    max_fat_g: float | None = Field(default=None, gt=0)
    max_saturated_fat_g: float | None = Field(default=None, gt=0)
    max_sugars_g: float | None = Field(default=None, gt=0)
    max_salt_g: float | None = Field(default=None, gt=0)

    def has_limits(self) -> bool:
        return any(value is not None for value in self.model_dump().values())


NutrientLevel = Literal["low", "medium", "high"]
NutritionState = Literal[
    "over_user_limit", "within_user_limits", "no_user_limits", "no_nutrition_data"
]


class NutrientComparison(Contract):
    nutrient: NutrientId
    value: float
    level: NutrientLevel | None = None
    user_limit: float | None = None
    over_user_limit: bool | None = None


class NutritionComparison(Contract):
    """Created by Python code only; the model explains it but cannot change it."""

    state: NutritionState
    basis: NutritionBasis | None = None
    nutrients: list[NutrientComparison] = []
    explanation: str
    source_id: str | None = None
    estimated: bool = False
    estimate_confidence: Literal["low", "medium", "high"] | None = None


class AllergenId(StrEnum):
    CEREALS_WITH_GLUTEN = "cereals_with_gluten"
    CRUSTACEANS = "crustaceans"
    EGGS = "eggs"
    FISH = "fish"
    PEANUTS = "peanuts"
    SOYBEANS = "soybeans"
    MILK = "milk"
    NUTS = "nuts"
    CELERY = "celery"
    MUSTARD = "mustard"
    SESAME = "sesame"
    SULPHITES = "sulphites"
    LUPIN = "lupin"
    MOLLUSCS = "molluscs"


class AllergenProfile(Contract):
    """Allergens selected by the user for the active session."""

    selected_allergens: list[AllergenId]

    @field_validator("selected_allergens")
    @classmethod
    def selected_allergens_are_unique(cls, values: list[AllergenId]) -> list[AllergenId]:
        if len(values) != len(set(values)):
            raise ValueError("An allergen may only be selected once.")
        return values


LabelLanguage = Literal["pt", "en", "unsupported", "unknown"]
LabelField = Literal["language", "ingredients_text", "contains_text", "may_contain_text"]


class LabelExtraction(Contract):
    """Extracted label fields; text values retain their original spelling and punctuation."""

    language: LabelLanguage
    ingredients_text: str | None = None
    contains_text: str | None = None
    may_contain_text: str | None = None
    uncertain_fields: list[LabelField] = []
    uncertain_terms: list[str] = []
    is_complete: bool
    human_reviewed: bool = False
    nutrition: NutritionFacts | None = None


EvidenceLocation = Literal["ingredients", "contains", "may_contain"]
EvidenceType = Literal[
    "direct_match",
    "possible_match",
    "legal_exception_review",
    "threshold_unknown",
    "below_threshold",
    "unresolved_extraction",
]


class AllergenEvidence(Contract):
    """A quoted label passage associated with a reviewed allergen reference."""

    allergen_id: AllergenId
    location: EvidenceLocation
    evidence_type: EvidenceType
    quote: str
    source_id: str
    source_version: str


class SourceReference(Contract):
    source_id: str
    title: str
    url: str
    jurisdiction: str
    version: str


class AllergenReference(Contract):
    allergen_id: AllergenId
    name_en: str
    name_pt: str
    match_terms_en: tuple[str, ...]
    match_terms_pt: tuple[str, ...]
    exception_terms_en: tuple[str, ...] = ()
    exception_terms_pt: tuple[str, ...] = ()
    legal_note_en: str | None = None
    legal_note_pt: str | None = None

    @model_validator(mode="after")
    def names_are_in_match_terms(self) -> "AllergenReference":
        if self.name_en.casefold() not in {term.casefold() for term in self.match_terms_en}:
            raise ValueError("The English canonical name must be included in its match terms.")
        if self.name_pt.casefold() not in {term.casefold() for term in self.match_terms_pt}:
            raise ValueError("The Portuguese canonical name must be included in its match terms.")
        return self


class AllergenCatalog(Contract):
    source: SourceReference
    allergens: tuple[AllergenReference, ...]

    @model_validator(mode="after")
    def contains_each_eu_allergen_once(self) -> "AllergenCatalog":
        ids = [allergen.allergen_id for allergen in self.allergens]
        if len(ids) != len(AllergenId) or set(ids) != set(AllergenId):
            raise ValueError("The EU catalog must contain each of the 14 allergen groups once.")
        return self


RiskState = Literal[
    "risk_found",
    "possible_risk",
    "no_match_found_in_readable_text",
    "cannot_assess",
]


class RiskAssessment(Contract):
    """Assessment created by deterministic application code, with supporting evidence."""

    state: RiskState
    evidence: list[AllergenEvidence] = []
    explanation: str


ToolOutcome = Literal["ok", "needs_input", "error"]


class ToolResult(Contract):
    outcome: ToolOutcome
    message: str
    assessment: RiskAssessment | None = None
    nutrition: NutritionComparison | None = None
