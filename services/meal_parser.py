import re
from typing import Any


_SEGMENT_PATTERN = re.compile(
    r"^\s*(?P<amount>\d+(?:\.\d+)?|half|a|an|one|two|three|four|five)\s*"
    r"(?P<unit>grams?|g|kilograms?|kg|ounces?|oz|cups?|bowls?|servings?|"
    r"portions?|pieces?|items?)?\s+(?P<food>.+?)\s*$",
    re.IGNORECASE,
)
_AMOUNTS = {
    "a": 1.0,
    "an": 1.0,
    "one": 1.0,
    "two": 2.0,
    "three": 3.0,
    "four": 4.0,
    "five": 5.0,
    "half": 0.5,
}
_ALIASES = (
    {"dal", "daal", "lentil", "lentils"},
    {"rice", "white rice", "cooked rice"},
)
_NUTRIENTS = ("calories", "protein", "carbs", "fats", "fiber", "sugar", "sodium_mg")


def _normalize(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", value.lower()).strip()


def _food_variants(name: str) -> set[str]:
    normalized = _normalize(name)
    variants = {normalized}
    for aliases in _ALIASES:
        if normalized in aliases:
            variants.update(aliases)
    return variants


def _match_food(description: str, foods: list[dict[str, Any]]) -> dict[str, Any] | None:
    normalized = _normalize(description)
    matches = []
    for food in foods:
        for variant in _food_variants(str(food.get("name", ""))):
            if normalized == variant or f" {variant} " in f" {normalized} ":
                matches.append((len(variant), food))
    return max(matches, key=lambda match: match[0])[1] if matches else None


def _portion_grams(amount: float, unit: str, food_name: str) -> float:
    unit = unit.lower().rstrip("s")
    name = _normalize(food_name)

    if unit in {"g", "gram"}:
        return amount
    if unit in {"kg", "kilogram"}:
        return amount * 1000
    if unit in {"oz", "ounce"}:
        return amount * 28.35

    is_rice = "rice" in name
    is_lentils = any(word in name for word in ("dal", "daal", "lentil"))
    if unit == "cup":
        serving_grams = 158 if is_rice else 198 if is_lentils else 240
    elif unit == "bowl":
        serving_grams = 180 if is_rice else 240 if is_lentils else 300
    elif unit in {"serving", "portion"}:
        serving_grams = 158 if is_rice else 198 if is_lentils else 150
    elif unit in {"piece", "item"}:
        serving_grams = 100
    else:
        serving_grams = 100
    return amount * serving_grams


def parse_meal_description(
    description: str, foods: list[dict[str, Any]]
) -> list[dict[str, Any]]:
    if not isinstance(description, str) or not description.strip():
        raise ValueError("Describe at least one food and portion.")
    if len(description) > 500:
        raise ValueError("Meal descriptions must be 500 characters or fewer.")

    segments = re.split(r"\s*,\s*|\s*;\s*|\s+and\s+", description.strip(), flags=re.IGNORECASE)
    if len(segments) > 20:
        raise ValueError("Describe no more than 20 foods at a time.")

    items = []
    for segment in segments:
        match = _SEGMENT_PATTERN.fullmatch(segment)
        if match is None:
            raise ValueError(f"Could not understand meal portion: “{segment.strip()}”.")
        amount_text = match.group("amount").lower()
        amount = _AMOUNTS.get(amount_text)
        if amount is None:
            amount = float(amount_text)
        if amount <= 0 or amount > 5000:
            raise ValueError("Each food amount must be greater than 0 and no more than 5000.")

        food_description = match.group("food").strip()
        food = _match_food(food_description, foods)
        if food is None:
            raise ValueError(
                f"Could not match “{food_description}” to a saved food. "
                "Add it to the food library first."
            )

        quantity_grams = _portion_grams(amount, match.group("unit") or "", food["name"])
        factor = quantity_grams / 100
        totals = {
            nutrient: float(food.get(f"{nutrient}_per_100g", 0)) * factor
            for nutrient in _NUTRIENTS
        }
        items.append(
            {
                "food": food,
                "quantity_grams": quantity_grams,
                "totals": totals,
            }
        )
    return items
