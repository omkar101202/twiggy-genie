"""Allergen normalisation and the dish-name check.

Any allergen text is accepted. Known names and aliases map to canonical names;
unknown text is kept (trimmed, lower-case, single spaces) so it can still be
matched against dish names.
"""
import re

KNOWN = ("dairy", "egg", "fish", "gluten", "peanut", "shellfish", "soy", "tree_nut")

# User wording -> canonical allergens. One alias may cover several allergens.
ALIASES: dict[str, tuple[str, ...]] = {
    "peanuts": ("peanut",), "groundnut": ("peanut",), "groundnuts": ("peanut",), "moongphali": ("peanut",),
    "tree nut": ("tree_nut",), "tree nuts": ("tree_nut",), "tree-nut": ("tree_nut",), "tree-nuts": ("tree_nut",),
    "treenut": ("tree_nut",), "cashew": ("tree_nut",), "cashews": ("tree_nut",), "kaju": ("tree_nut",),
    "almond": ("tree_nut",), "almonds": ("tree_nut",), "badam": ("tree_nut",), "walnut": ("tree_nut",),
    "walnuts": ("tree_nut",), "pistachio": ("tree_nut",), "pistachios": ("tree_nut",), "pista": ("tree_nut",),
    "nut": ("peanut", "tree_nut"), "nuts": ("peanut", "tree_nut"),
    "milk": ("dairy",), "lactose": ("dairy",), "paneer": ("dairy",), "cheese": ("dairy",), "ghee": ("dairy",),
    "butter": ("dairy",), "curd": ("dairy",), "dahi": ("dairy",), "cream": ("dairy",),
    "wheat": ("gluten",), "maida": ("gluten",),
    "eggs": ("egg",), "anda": ("egg",),
    "soya": ("soy",), "soybean": ("soy",), "soybeans": ("soy",), "soya bean": ("soy",), "tofu": ("soy",),
    "prawn": ("shellfish",), "prawns": ("shellfish",), "shrimp": ("shellfish",), "shrimps": ("shellfish",),
    "crab": ("shellfish",), "lobster": ("shellfish",), "shell fish": ("shellfish",),
    "fishes": ("fish",), "seafood": ("fish", "shellfish"), "sea food": ("fish", "shellfish"),
}

# Whole words in a dish name that imply an allergen.
NAME_KEYWORDS: dict[str, tuple[str, ...]] = {
    "dairy": ("paneer", "cheese", "butter", "ghee", "curd", "dahi", "lassi", "raita", "kheer", "malai",
              "cream", "milk", "kulfi", "rabri", "rasmalai", "makhani", "custard", "khoya"),
    "gluten": ("wheat", "maida", "naan", "roti", "paratha", "kulcha", "bhatura", "bhature", "puri", "poori",
               "noodles", "pasta", "bread", "bun", "burger", "pizza", "sandwich", "samosa", "kachori", "cake",
               "brownie", "pav", "upma", "rava", "sooji", "semolina", "momo", "momos"),
    "peanut": ("peanut", "peanuts", "groundnut", "moongphali"),
    "tree_nut": ("cashew", "kaju", "almond", "badam", "pista", "pistachio", "walnut", "akhrot"),
    "shellfish": ("prawn", "prawns", "shrimp", "crab", "lobster"),
    "fish": ("fish", "pomfret", "surmai", "tuna", "salmon"),
    "egg": ("egg", "eggs", "omelette", "anda"),
    "soy": ("soy", "soya", "tofu"),
}


def clean_term(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower().replace("_", " ")).strip()


def normalise(terms: list[str]) -> list[str]:
    """Map user allergen text to canonical names; keep unknown text. Sorted, no duplicates, no empties."""
    out: set[str] = set()
    for raw in terms:
        t = clean_term(raw)
        if not t:
            continue
        key = t.replace(" ", "_")
        if key in KNOWN:
            out.add(key)
        elif t in ALIASES:
            out.update(ALIASES[t])
        else:
            out.add(t)
    return sorted(out)


def _words(name: str) -> list[str]:
    return re.findall(r"[a-z]+", name.lower())


def infer_from_name(name: str) -> list[str]:
    """Canonical allergens implied by words in a dish name."""
    words = set(_words(name))
    return sorted(a for a, keys in NAME_KEYWORDS.items() if words.intersection(keys))


def name_mentions(name: str, term: str) -> bool:
    """True when a normalised allergen term (known or free text) appears in the dish name.

    Known allergens match their keywords; any term also matches itself as a whole
    word or phrase, with an optional plural 's'.
    """
    words = _words(name)
    if term in NAME_KEYWORDS and set(words).intersection(NAME_KEYWORDS[term]):
        return True
    phrase = _words(term.replace("_", " "))
    if not phrase:
        return False
    n = len(phrase)
    for i in range(len(words) - n + 1):
        window = words[i:i + n]
        if window[:-1] == phrase[:-1] and window[-1] in (phrase[-1], phrase[-1] + "s"):
            return True
    return False
