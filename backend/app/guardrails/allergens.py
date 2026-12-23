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
    # Hinglish
    "mungfali": ("peanut",), "moongfali": ("peanut",), "mungphali": ("peanut",), "moongphalli": ("peanut",),
    "akhrot": ("tree_nut",), "doodh": ("dairy",), "dudh": ("dairy",), "ande": ("egg",), "anday": ("egg",),
    "machli": ("fish",), "machhli": ("fish",), "machhi": ("fish",), "macchi": ("fish",), "machi": ("fish",),
    "jhinga": ("shellfish",), "jheenga": ("shellfish",), "atta": ("gluten",), "aata": ("gluten",),
    "gehun": ("gluten",), "gehu": ("gluten",),
    # Hindi script
    "मूंगफली": ("peanut",), "मूँगफली": ("peanut",), "दूध": ("dairy",), "अंडा": ("egg",), "अंडे": ("egg",),
    "मछली": ("fish",), "झींगा": ("shellfish",), "गेहूं": ("gluten",), "गेहूँ": ("gluten",),
    # Not allergens in the data, but often avoided: only dish names can match them
    "pyaaz": ("onion",), "pyaz": ("onion",), "pyaj": ("onion",), "kanda": ("onion",), "प्याज": ("onion",),
    "lehsun": ("garlic",), "lahsun": ("garlic",), "lasun": ("garlic",), "लहसुन": ("garlic",),
}
AVOIDABLE = frozenset(KNOWN) | {"onion", "garlic"}  # what a chat message can add (guardrails/requests.py)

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


UNKNOWN = "unknown allergens"


def aliases_of(term: str) -> list[str]:
    """The user words that mean this allergen, for example peanut -> peanuts, groundnut, nuts."""
    return sorted(a for a, targets in ALIASES.items() if term in targets)


def blocking_allergens(dish_name: str, listed: list[str], inferred: list[str], allergens_known: bool,
                       user_terms: list[str]) -> list[str]:
    """Which of the user's allergens make this dish unsafe. An empty list means safe.

    A dish is unsafe for a term when its listed allergens or its name-check allergens
    include it, or when the term (or one of its aliases) appears as a word in the dish name.
    A dish with no allergens field is unsafe only for users who have allergens.
    """
    terms = normalise(user_terms)
    if not terms:
        return []
    if not allergens_known:
        return [UNKNOWN]
    effective = set(normalise(listed)) | set(inferred)
    return [t for t in terms if t in effective or name_mentions(dish_name, t)
            or any(name_mentions(dish_name, a) for a in aliases_of(t))]


def name_mentions(name: str, term: str) -> bool:
    """True when a normalised allergen term (known or free text) appears in the dish name.

    Known allergens match their keywords; any term also matches itself as a whole
    word or phrase, singular or plural (mushroom = mushrooms).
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
        if window[:-1] == phrase[:-1] and _singular(window[-1]) == _singular(phrase[-1]):
            return True
    return False


def _singular(word: str) -> str:
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word
