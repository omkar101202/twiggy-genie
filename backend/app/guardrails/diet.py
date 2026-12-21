"""The four diets and which dishes each one allows.

veg: veg_type veg only. jain: veg and Jain-friendly. eggetarian: veg or egg. nonveg: everything.
"""

DIETS = ("veg", "eggetarian", "jain", "nonveg")

DIET_LABELS = {"veg": "Veg", "eggetarian": "Eggetarian", "jain": "Jain", "nonveg": "Non-veg"}


def diet_block_reason(diet: str, veg_type: str, jain_friendly: bool) -> str | None:
    """None when the dish fits the diet, otherwise a short reason."""
    if diet == "nonveg":
        return None
    if diet == "eggetarian":
        return None if veg_type in ("veg", "egg") else "not eggetarian (contains meat or fish)"
    if diet in ("veg", "jain") and veg_type != "veg":
        return f"not vegetarian ({'contains egg' if veg_type == 'egg' else 'contains meat or fish'})"
    if diet == "jain" and not jain_friendly:
        return "not Jain-friendly"
    if diet in ("veg", "jain"):
        return None
    return "unknown diet"  # never allow a dish for a diet we don't recognise
