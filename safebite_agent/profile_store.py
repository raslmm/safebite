"""MongoDB persistence for a user's explicit allergy profile."""

from dataclasses import dataclass
from datetime import UTC, datetime
from hashlib import sha256
from typing import Any
from uuid import uuid4

from pymongo import MongoClient
from pymongo.collection import Collection
from pymongo.errors import PyMongoError

from safebite_agent.schemas import AllergenId, AllergenProfile, NutritionFacts, NutritionLimits

COLLECTION_NAME = "user_profiles"
SCANNED_GOODS_COLLECTION_NAME = "user_scanned_goods"
CONSENT_VERSION = "allergy-profile-v1"


class ProfileStoreError(RuntimeError):
    """User-safe MongoDB profile storage error."""


@dataclass(frozen=True)
class StoredProfile:
    allergens: AllergenProfile
    preferred_language: str
    consented_at: datetime


@dataclass(frozen=True)
class StoredAllergyProfile:
    profile_id: str
    name: str
    allergens: AllergenProfile
    preferred_language: str
    nutrition_limits: NutritionLimits | None = None


@dataclass(frozen=True)
class StoredGood:
    good_id: str
    name: str
    product_code: str
    ingredients_text: str
    contains_text: str
    may_contain_text: str
    language: str
    source: str
    saved_at: datetime
    nutrition: NutritionFacts | None = None


@dataclass(frozen=True)
class StoredBmi:
    bmi: float
    category: str
    height_cm: float
    weight_kg: float
    saved_at: datetime


def _stored_nutrition(value: Any) -> NutritionFacts | None:
    """Read saved nutrition values; an old or damaged record just has no nutrition."""
    if not isinstance(value, dict):
        return None
    try:
        return NutritionFacts.model_validate(value)
    except ValueError:
        return None


def identity_key(issuer: str, subject: str) -> str:
    """Return a stable, pseudonymous key for one authentication issuer/subject pair."""
    issuer = issuer.strip()
    subject = subject.strip()
    if not issuer or not subject:
        raise ProfileStoreError("The login provider did not supply a stable user identity.")
    return sha256(f"{issuer}\0{subject}".encode()).hexdigest()


class MongoProfileStore:
    """Server-side profile repository scoped to an authenticated application identity."""

    def __init__(self, uri: str, database: str) -> None:
        if not uri.strip():
            raise ProfileStoreError("MONGODB_URI is not configured in app secrets.")
        if not database.strip():
            raise ProfileStoreError("MONGODB_DATABASE is not configured in app secrets.")
        try:
            self._client: MongoClient[dict[str, Any]] = MongoClient(
                uri,
                serverSelectionTimeoutMS=5000,
            )
            self._profiles: Collection[dict[str, Any]] = self._client[database][COLLECTION_NAME]
            self._goods: Collection[dict[str, Any]] = self._client[database][
                SCANNED_GOODS_COLLECTION_NAME
            ]
        except PyMongoError:
            raise ProfileStoreError("Could not configure the MongoDB connection.") from None

    def ping(self) -> None:
        try:
            self._client.admin.command("ping")
        except PyMongoError:
            raise ProfileStoreError(
                "Could not connect to MongoDB. Check the URI, database user, and Atlas network access list."
            ) from None

    def load(self, user_key: str) -> StoredProfile | None:
        try:
            document = self._profiles.find_one({"_id": user_key})
        except PyMongoError:
            raise ProfileStoreError("Could not load the saved allergy profile.") from None

        if document is None:
            return None

        try:
            allergens = AllergenProfile(
                selected_allergens=[AllergenId(value) for value in document["allergens"]]
            )
            consented_at = document["consented_at"]
            if not isinstance(consented_at, datetime):
                raise TypeError("consent timestamp missing")
            language = str(document.get("preferred_language", "en"))
            if language not in {"en", "pt"}:
                raise ValueError("unsupported preferred language")
            return StoredProfile(
                allergens=allergens,
                preferred_language=language,
                consented_at=consented_at,
            )
        except (KeyError, TypeError, ValueError):
            raise ProfileStoreError(
                "The saved allergy profile is invalid. Delete it and create it again."
            ) from None

    def list_profiles(self, user_key: str) -> list[StoredAllergyProfile]:
        """Load named profiles, exposing legacy single-profile data as a default profile."""
        try:
            document = self._profiles.find_one({"_id": user_key})
        except PyMongoError:
            raise ProfileStoreError("Could not load the saved allergy profiles.") from None
        if document is None:
            return []

        try:
            raw_profiles = document.get("profiles")
            if not isinstance(raw_profiles, list):
                if "allergens" not in document:
                    return []
                return [
                    StoredAllergyProfile(
                        profile_id="default",
                        name="My profile",
                        allergens=AllergenProfile(
                            selected_allergens=[
                                AllergenId(value) for value in document["allergens"]
                            ]
                        ),
                        preferred_language=str(document.get("preferred_language", "en")),
                    )
                ]

            profiles: list[StoredAllergyProfile] = []
            for item in raw_profiles:
                if not isinstance(item, dict):
                    raise TypeError("profile entry is not an object")
                language = str(item.get("preferred_language", "en"))
                if language not in {"en", "pt"}:
                    raise ValueError("unsupported preferred language")
                profiles.append(
                    StoredAllergyProfile(
                        profile_id=str(item["profile_id"]),
                        name=str(item["name"]),
                        allergens=AllergenProfile(
                            selected_allergens=[
                                AllergenId(value) for value in item["allergens"]
                            ]
                        ),
                        preferred_language=language,
                        nutrition_limits=(
                            NutritionLimits.model_validate(item["nutrition_limits"])
                            if item.get("nutrition_limits")
                            else None
                        ),
                    )
                )
            return profiles
        except (KeyError, TypeError, ValueError):
            raise ProfileStoreError(
                "A saved allergy profile is invalid. Edit or remove it before continuing."
            ) from None

    def active_profile_id(self, user_key: str) -> str | None:
        """Return the saved active profile, falling back to the legacy default profile."""
        try:
            document = self._profiles.find_one({"_id": user_key})
        except PyMongoError:
            raise ProfileStoreError("Could not load the active allergy profile.") from None
        if document is None:
            return None
        active_id = document.get("active_profile_id")
        profiles = document.get("profiles")
        if isinstance(profiles, list):
            profile_ids = [
                str(item["profile_id"])
                for item in profiles
                if isinstance(item, dict) and item.get("profile_id")
            ]
            if active_id in profile_ids:
                return str(active_id)
            return profile_ids[0] if profile_ids else None
        return "default" if document.get("allergens") is not None else None

    def save_profiles(
        self,
        user_key: str,
        profiles: list[StoredAllergyProfile],
        active_profile_id: str | None,
    ) -> None:
        """Save a user's named allergy profiles while keeping legacy fields readable."""
        ids = [profile.profile_id for profile in profiles]
        names = [profile.name.strip().casefold() for profile in profiles]
        if len(ids) != len(set(ids)) or any(not value for value in ids):
            raise ProfileStoreError("Profile identifiers must be unique and non-empty.")
        if any(not name for name in names) or len(names) != len(set(names)):
            raise ProfileStoreError("Profile names must be non-empty and unique.")
        if any(profile.preferred_language not in {"en", "pt"} for profile in profiles):
            raise ProfileStoreError("Preferred language must be English or Portuguese.")
        if active_profile_id is not None and active_profile_id not in ids:
            raise ProfileStoreError("The active profile does not exist.")

        active = next(
            (profile for profile in profiles if profile.profile_id == active_profile_id), None
        )
        now = datetime.now(UTC)
        try:
            self._profiles.update_one(
                {"_id": user_key},
                {
                    "$set": {
                        "profiles": [
                            {
                                "profile_id": profile.profile_id,
                                "name": profile.name.strip(),
                                "allergens": [
                                    item.value for item in profile.allergens.selected_allergens
                                ],
                                "preferred_language": profile.preferred_language,
                                "nutrition_limits": (
                                    profile.nutrition_limits.model_dump(exclude_none=True)
                                    if profile.nutrition_limits
                                    and profile.nutrition_limits.has_limits()
                                    else None
                                ),
                            }
                            for profile in profiles
                        ],
                        "active_profile_id": active_profile_id,
                        "allergens": (
                            [item.value for item in active.allergens.selected_allergens]
                            if active
                            else []
                        ),
                        "preferred_language": active.preferred_language if active else "en",
                        "consent_version": CONSENT_VERSION,
                        "consented_at": now,
                        "updated_at": now,
                    },
                    "$setOnInsert": {"created_at": now},
                },
                upsert=True,
            )
        except PyMongoError:
            raise ProfileStoreError("Could not save the allergy profiles.") from None

    def save(
        self,
        user_key: str,
        profile: AllergenProfile,
        preferred_language: str,
    ) -> None:
        if preferred_language not in {"en", "pt"}:
            raise ProfileStoreError("Preferred language must be English or Portuguese.")
        now = datetime.now(UTC)
        try:
            self._profiles.update_one(
                {"_id": user_key},
                {
                    "$set": {
                        "allergens": [item.value for item in profile.selected_allergens],
                        "preferred_language": preferred_language,
                        "consent_version": CONSENT_VERSION,
                        "consented_at": now,
                        "updated_at": now,
                    },
                    "$setOnInsert": {"created_at": now},
                },
                upsert=True,
            )
        except PyMongoError:
            raise ProfileStoreError("Could not save the allergy profile.") from None

    def delete(self, user_key: str) -> None:
        try:
            self._profiles.delete_one({"_id": user_key})
        except PyMongoError:
            raise ProfileStoreError("Could not delete the saved allergy profile.") from None

    def save_bmi(
        self,
        user_key: str,
        *,
        bmi: float,
        category: str,
        height_cm: float,
        weight_kg: float,
    ) -> None:
        """Save the user's latest BMI result on their profile document."""
        if not (0 < bmi < 200 and 0 < height_cm < 300 and 0 < weight_kg < 700):
            raise ProfileStoreError("The BMI result is out of range and was not saved.")
        now = datetime.now(UTC)
        try:
            self._profiles.update_one(
                {"_id": user_key},
                {
                    "$set": {
                        "bmi": {
                            "value": round(bmi, 1),
                            "category": category,
                            "height_cm": round(height_cm, 1),
                            "weight_kg": round(weight_kg, 1),
                            "saved_at": now,
                        },
                        "updated_at": now,
                    },
                    "$setOnInsert": {"created_at": now},
                },
                upsert=True,
            )
        except PyMongoError:
            raise ProfileStoreError("Could not save your BMI to your profile.") from None

    def load_bmi(self, user_key: str) -> StoredBmi | None:
        """Return the user's last saved BMI, if any."""
        try:
            document = self._profiles.find_one({"_id": user_key})
        except PyMongoError:
            raise ProfileStoreError("Could not load your saved BMI.") from None
        record = document.get("bmi") if document else None
        if not isinstance(record, dict) or not isinstance(record.get("saved_at"), datetime):
            return None
        try:
            return StoredBmi(
                bmi=float(record["value"]),
                category=str(record.get("category", "")),
                height_cm=float(record["height_cm"]),
                weight_kg=float(record["weight_kg"]),
                saved_at=record["saved_at"],
            )
        except (KeyError, TypeError, ValueError):
            return None

    def list_scanned_goods(self, user_key: str) -> list[StoredGood]:
        """Return a user's saved product summaries, newest first."""
        try:
            documents = list(
                self._goods.find({"user_key": user_key}).sort("saved_at", -1).limit(100)
            )
        except PyMongoError:
            raise ProfileStoreError("Could not load your previously scanned goods.") from None
        try:
            return [
                StoredGood(
                    good_id=str(document["_id"]),
                    name=str(document.get("name", "Scanned product")),
                    product_code=str(document.get("product_code", "")),
                    ingredients_text=str(document.get("ingredients_text", "")),
                    contains_text=str(document.get("contains_text", "")),
                    may_contain_text=str(document.get("may_contain_text", "")),
                    language=str(document.get("language", "en")),
                    source=str(document.get("source", "photo")),
                    saved_at=document["saved_at"],
                    nutrition=_stored_nutrition(document.get("nutrition")),
                )
                for document in documents
                if isinstance(document.get("saved_at"), datetime)
            ]
        except (KeyError, TypeError, ValueError):
            raise ProfileStoreError("A saved product record is invalid.") from None

    def save_scanned_good(
        self,
        user_key: str,
        *,
        name: str,
        product_code: str,
        ingredients_text: str,
        contains_text: str,
        may_contain_text: str,
        language: str,
        source: str,
        nutrition: NutritionFacts | None = None,
    ) -> None:
        """Save reviewed label text, not the uploaded image, to one user's history."""
        now = datetime.now(UTC)
        code = product_code.strip()
        good_id = sha256(f"{user_key}\0{code}".encode()).hexdigest() if code else uuid4().hex
        try:
            self._goods.update_one(
                {"_id": good_id, "user_key": user_key},
                {
                    "$set": {
                        "user_key": user_key,
                        "name": name.strip() or "Scanned product",
                        "product_code": code,
                        "ingredients_text": ingredients_text,
                        "contains_text": contains_text,
                        "may_contain_text": may_contain_text,
                        "language": language,
                        "source": source,
                        "nutrition": nutrition.model_dump(mode="json") if nutrition else None,
                        "saved_at": now,
                    },
                    "$setOnInsert": {"created_at": now},
                },
                upsert=True,
            )
        except PyMongoError:
            raise ProfileStoreError("Could not save this scanned good to your profile.") from None

    def delete_scanned_good(self, user_key: str, good_id: str) -> None:
        try:
            self._goods.delete_one({"_id": good_id, "user_key": user_key})
        except PyMongoError:
            raise ProfileStoreError("Could not remove this scanned good.") from None

    def close(self) -> None:
        self._client.close()
