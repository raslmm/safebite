# SafeBite Tool Contracts

SafeBite exposes a small allowlisted tool set. The model can request tools, but Python validates
arguments and remains authoritative over risk decisions and user data changes.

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

## `extract_label`

Reads the pending JPG, JPEG, or PNG photo supplied by the current application session. It returns
structured English/Portuguese candidate text, product details, and uncertainty fields. The model
cannot provide a different image or invent missing text. The extracted text is staged for review;
it is not assessed until the user reviews and saves it.

```json
{
  "name": "extract_label",
  "arguments": {}
}
```

## `manage_profile`

Reads and changes the current user's allergy profiles. The `profile` argument accepts a displayed
profile number or exact profile name; Python resolves it against the authenticated session rather
than trusting a model-supplied database identifier.

Supported operations:

- `list` — return profile names, selected allergen IDs, and the active profile.
- `select` — choose an existing profile.
- `create` — create and select a named profile with one or more allergen IDs.
- `rename` — rename an existing profile.
- `add_allergens` — add one or more allergen groups to a profile.
- `remove_allergens` — prepare a removal request, which the UI must confirm.
- `delete` — prepare a profile deletion, which the UI must confirm.

Example:

```json
{
  "name": "manage_profile",
  "arguments": {
    "operation": "create",
    "name": "School",
    "allergens": ["milk", "fish"],
    "preferred_language": "en"
  }
}
```

Profile changes are scoped to the current authenticated user or guest session. Destructive changes
never execute from model output alone: the application shows a separate confirmation action and
revalidates the profile before applying it.

## `select_label`

Selects a saved, reviewed label for the current check. The model can refer to an item by its saved
name, displayed number, `last`, `latest`, or `current`. The application resolves the reference
against the current user's saved history and then `check_label` uses the selected text.
