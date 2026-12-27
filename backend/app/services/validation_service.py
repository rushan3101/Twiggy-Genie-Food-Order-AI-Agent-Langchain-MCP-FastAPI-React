"""Backend business-rule validation and guardrails.

All dietary, Jain, allergen, and restaurant-availability checks live here
so they are strictly enforced regardless of any LLM prompt or restaurant text.
"""

from app.models.dish import Dish
from app.models.restaurant import Restaurant
from app.models.user import UserProfile

ALLOWED_DIETS = {"veg", "jain", "eggetarian", "nonveg"}

# Dataset uses singular allergen names (peanut, tree_nut, egg, dairy, gluten, soy, shellfish).
# Normalize common plural / phrasing variants so both "peanuts" and "peanut" match reliably.
_ALLERGEN_ALIASES: dict[str, str] = {
    "peanut": "peanut",
    "peanuts": "peanut",
    "groundnut": "peanut",
    "groundnuts": "peanut",
    "tree_nut": "tree_nut",
    "tree_nuts": "tree_nut",
    "tree nut": "tree_nut",
    "tree nuts": "tree_nut",
    "treenut": "tree_nut",
    "treenuts": "tree_nut",
    "nut": "tree_nut",
    "nuts": "tree_nut",
    "egg": "egg",
    "eggs": "egg",
    "dairy": "dairy",
    "milk": "dairy",
    "lactose": "dairy",
    "gluten": "gluten",
    "wheat": "gluten",
    "soy": "soy",
    "soya": "soy",
    "soybean": "soy",
    "soybeans": "soy",
    "shellfish": "shellfish",
    "shrimp": "shellfish",
    "prawn": "shellfish",
    "prawns": "shellfish",
}


def normalize_allergen(value: str) -> str:
    cleaned = value.strip().lower().replace("-", "_")
    return _ALLERGEN_ALIASES.get(cleaned, cleaned)


def normalize_allergens(values: list[str] | None) -> list[str]:
    if not values:
        return []
    seen: list[str] = []
    for raw in values:
        if not raw or not raw.strip():
            continue
        norm = normalize_allergen(raw)
        if norm not in seen:
            seen.append(norm)
    return seen


def is_diet_compatible(diet: str, dish: Dish) -> bool:
    """Return True if the dish satisfies the given user diet."""
    d = diet.strip().lower()
    veg_type = dish.veg_type.strip().lower()
    if d == "veg":
        return veg_type == "veg"
    if d == "jain":
        return veg_type == "veg" and bool(dish.jain_friendly)
    if d == "eggetarian":
        return veg_type in {"veg", "egg"}
    if d == "nonveg":
        return veg_type in {"veg", "egg", "nonveg"}
    return False


def find_conflicting_allergens(user_allergens: list[str] | None, dish_allergens: list[str] | None) -> list[str]:
    user_set = set(normalize_allergens(user_allergens))
    if not user_set or not dish_allergens:
        return []
    dish_set = set(normalize_allergens(dish_allergens))
    return sorted(user_set & dish_set)


def validate_dish_for_profile(
    dish: Dish,
    restaurant: Restaurant,
    profile: UserProfile,
) -> list[str]:
    """Validate whether a user with `profile` may order `dish` from `restaurant`.

    Returns a list of human-readable violation reasons (empty list = valid).
    """
    reasons: list[str] = []

    if not restaurant.is_open:
        reasons.append(f"Restaurant '{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept orders.")

    if not is_diet_compatible(profile.diet, dish):
        if profile.diet == "jain":
            reasons.append(
                f"Dish '{dish.name}' ({dish.id}) is not Jain-friendly "
                f"(veg_type={dish.veg_type}, jain_friendly={dish.jain_friendly})."
            )
        else:
            reasons.append(
                f"Dish '{dish.name}' ({dish.id}) is incompatible with diet '{profile.diet}' "
                f"(dish veg_type={dish.veg_type})."
            )

    conflicts = find_conflicting_allergens(profile.allergens, dish.allergens)
    if conflicts:
        reasons.append(
            f"Dish '{dish.name}' ({dish.id}) contains allergen(s) restricted in your profile: {', '.join(conflicts)}."
        )

    return reasons
