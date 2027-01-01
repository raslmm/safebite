# Tool Contracts

## `check_label`

## Purpose

Compare the active user's selected EU allergen groups with label text they supplied and reviewed.
Python performs the comparison and returns a `RiskAssessment`; the model does not choose or alter
its risk state.

## Model-facing schema

`check_label` accepts an empty JSON object. It has no model-controlled arguments. The application
provides the active profile and reviewed label to the Python tool gateway, so the model cannot
change the profile or replace the text being checked.

## Python input and result

- Input: `AllergenProfile` and `LabelExtraction`, held by the current app turn.
- Validation: `CheckLabelArguments` rejects extra or malformed arguments; `run_tool` only dispatches
  registered names.
- Result: `ToolResult` contains an outcome, user-safe message, and optional deterministic assessment
  with evidence, source ID, and reference version.
- Unavailable tools and invalid arguments return an error result; they never produce a risk state.

## Safety behavior

- The profile is supplied by application code, not model arguments.
- Label text is untrusted data and is included in the agent context as quoted label content.
- Incomplete, unsupported, or unreviewed uncertain input cannot be assessed.
- “May contain”, unresolved terms, unknown sulphite quantity, and exception phrases stay possible
  risks or require review.
- A no-match result must retain the caveat that it is not a safety guarantee.

## Example call

```json
{
  "name": "check_label",
  "arguments": {}
}
```

## `compare_nutrition`

### Purpose

Compare the reviewed label's per-100 g (or per-100 ml) nutrition values with fixed reference levels
and the active profile's optional nutrition limits. Python performs the comparison and returns a
`NutritionComparison`; the model does not compute, estimate or change any value or level.

### Model-facing schema

`compare_nutrition` accepts an empty JSON object, like `check_label`. The application supplies the
reviewed `LabelExtraction.nutrition` and the active profile's `NutritionLimits`.

### Python input and result

- Input: `NutritionFacts` (reviewed, range-checked; saturates cannot exceed fat and sugars cannot
  exceed carbohydrate) and optional `NutritionLimits`.
- Result: `ToolResult.nutrition` with a state (`over_user_limit`, `within_user_limits`,
  `no_user_limits`, `no_nutrition_data`), one row per printed nutrient with its value, level
  (fat, saturates, sugars and salt only), the user's limit and whether it is exceeded, plus the
  reference source ID `uk-fsa-fop-2016`.
- No reviewed values returns `needs_input` with `no_nutrition_data`.

### Reference levels (per 100 g; drinks per 100 ml use half)

| Nutrient | Low (≤) | High (>) |
|---|---|---|
| Fat | 3.0 g | 17.5 g |
| Saturates | 1.5 g | 5.0 g |
| Sugars | 5.0 g | 22.5 g |
| Salt | 0.3 g | 1.5 g |

### Example call

```json
{
  "name": "compare_nutrition",
  "arguments": {}
}
```
