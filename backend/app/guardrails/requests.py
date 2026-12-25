"""What the user's own words ask for: the dish they named, and the amounts they stated.

- A user names a dish when their message has words that appear in dish names in the catalogue
  ("chicken biryani", "egg fried rice", "masala dosa"). Size and filler words ("regular", "combo", "veg")
  don't count, and nor do words after "no", "without", "not", "avoid" or "allergic to", or before "free"
  ("no peanuts", "gluten free"), nor words just before "nahi" or "mat" ("paneer nahi"). Generic requests
  ("something spicy", "a dessert", "jain lunch") name no dish.
- A dish matches when its name has every word the user named (singular or plural). Anything else is an
  alternative: Genie may offer it, but it goes in the cart only after the user agrees (genie/loop.py).
- Amounts the user stated are the numbers in their own messages ("under 300", "₹2,000"). A max_total that
  isn't one of them is not the user's limit and is ignored.
- Diet and allergen words in a search ("veg", "jain", "gluten free", "no dairy") are filters, never text to
  match: they come from the profile and exclude_allergens (search_words).
"""
import re
from dataclasses import dataclass, field

from app.guardrails.allergens import AVOIDABLE, KNOWN, normalise

GENERIC = {"combo", "large", "regular", "special", "veg", "small", "medium", "half", "full", "plate", "and", "with",
           "of", "the", "in", "style"}
NEGATORS = {"no", "without", "not", "avoid", "except", "minus", "allergic", "bina"}
NEGATED_AFTER = {"nahi", "nahin", "mat"}  # "paneer nahi, dal do": paneer isn't asked for
SKIP_AFTER_NEGATOR = 2  # "no peanuts", "allergic to soy", "without dairy please"


def _singular(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def _words(text: str) -> list[str]:
    return re.findall(r"[a-z]+", (text or "").lower())


def dish_vocabulary(dish_names) -> frozenset[str]:
    """The words that name dishes, from the catalogue's dish names (singular)."""
    return frozenset(_singular(w) for n in dish_names for w in _words(n)) - GENERIC


def asked_dish_words(message: str, vocabulary: frozenset[str]) -> list[str]:
    """The dish words the user named in this message, in order; [] for a generic request."""
    clauses = [_words(c) for c in CLAUSE_BREAK.split((message or "").lower())]
    words = [w for c in clauses for w in c]
    clause_of = [k for k, c in enumerate(clauses) for _ in c]
    out, skip = [], 0
    for i, w in enumerate(words):
        if w in NEGATORS:
            skip = SKIP_AFTER_NEGATOR + (1 if w == "allergic" else 0)  # "allergic to soy"
            continue
        if skip:
            skip -= 1
            continue
        if i + 1 < len(words) and words[i + 1] == "free":  # "gluten free"
            continue
        if any(words[j] in NEGATED_AFTER and clause_of[j] == clause_of[i]  # "paneer tikka bilkul nahi"
               for j in range(i + 1, min(i + 4, len(words)))):
            continue
        s = _singular(w)
        if s in vocabulary and s not in out:
            out.append(s)
    return out


def dish_matches(dish_name: str, asked: list[str]) -> bool:
    """True when the dish's name has every word the user named (always true for a generic request)."""
    have = {_singular(w) for w in _words(dish_name)}
    return all(a in have for a in asked)


VEG_WORDS = {"veg", "vegetarian", "vegetarians", "jain"}  # narrow a search to veg dishes
DIET_WORDS = {"eggetarian", "nonveg"}  # the profile decides; nothing to add
ALLERGY_WORDS = {"allergy", "allergies", "allergic", "allergen", "allergens", "free", "to"}
BARE_ALLERGENS = {"gluten", "dairy", "lactose"}  # never part of a dish's name, so they mean "without"
FILLER = {"food", "foods", "meal", "meals", "dish", "dishes", "item", "items", "option", "options", "something",
          "anything", "some", "any", "please"}


@dataclass
class SearchWords:
    text: str | None  # what is left to match against names, or None
    veg_only: bool = False
    allergens: list[str] = field(default_factory=list)  # to add to exclude_allergens
    moved: list[str] = field(default_factory=list)  # the words taken out, for the tool's answer


def _allergen(words: list[str], i: int) -> tuple[list[str], int]:
    """Canonical allergens named at words[i] (one or two words), and how many words that took."""
    for n in (2, 1):
        if i + n <= len(words):
            found = normalise([" ".join(words[i:i + n])])
            if found and set(found) <= set(KNOWN):
                return found, n
    return [], 0


def search_words(text: str | None) -> SearchWords:
    """Diet and allergen words are never searched for as dish, cuisine or restaurant text: they come from
    the profile and exclude_allergens. "jain gluten free food" -> no text, veg only, without gluten.
    Narrowing only: a word can add the veg-only filter or an allergen to avoid, never remove one."""
    words = re.findall(r"[a-z0-9]+", (text or "").lower())
    out, kept, i = SearchWords(None), [], 0
    while i < len(words):
        w, nxt = words[i], words[i + 1] if i + 1 < len(words) else ""
        if w in ("non", "not", "pure") and nxt in ("veg", "vegetarian"):
            out.veg_only |= w == "pure"
            out.moved.append(f"{w} {nxt}")
            i += 2
            continue
        if w in VEG_WORDS or w in DIET_WORDS:
            out.veg_only |= w in VEG_WORDS
            out.moved.append(w)
            i += 1
            continue
        if w in ("no", "without", "not"):
            found, n = _allergen(words, i + 1)
            if found:
                out.allergens += found
                out.moved.append(" ".join(words[i:i + 1 + n]))
                i += 1 + n
                continue
        if nxt == "free" and w not in ALLERGY_WORDS:  # "gluten free", "onion free": any text is an allergen
            out.allergens += normalise([w])
            out.moved.append(f"{w} free")
            i += 2
            continue
        found, n = _allergen(words, i)
        if found and (w in BARE_ALLERGENS or
                      (i > 0 and words[i - 1] in ("allergic", "to"))):
            out.allergens += found
            out.moved.append(" ".join(words[i:i + n]))
            i += n
            continue
        if w in ALLERGY_WORDS or w in FILLER:
            i += 1
            continue
        kept.append(w)
        i += 1
    out.text = " ".join(kept) or None
    out.allergens = sorted(set(out.allergens))
    return out


# An allergen word in a chat message counts only next to an avoid word: before it ("no peanuts", "bina
# mungfali", "allergic to soy") or after it ("moongphali nahi", "doodh se allergy hai", "pyaaz mat daalna").
# "anda curry jaisa kuch" names egg as food, not as something to avoid, so it adds nothing.
AVOID_BEFORE = {"no", "without", "avoid", "bina", "allergic", "allergy", "बिना"}
AVOID_AFTER = {"nahi", "nahin", "mat", "allergy", "allergic", "free", "नहीं", "मत", "एलर्जी"}
SKIP_NEAR_AVOID = {"to", "from", "se", "ki", "ka", "ke", "ko", "bilkul", "ekdum", "bhi", "hai", "hain", "any",
                   "से", "की", "का", "के", "बिल्कुल", "भी"}
JOINERS = {"and", "or", "aur", "ya", "&", "और", "या"}
CLAUSE_BREAK = re.compile(r"[,.;!?।\n]|\b(?:but|lekin|magar|par)\b")
TOKEN = re.compile(r"[\u0900-\u0963\u0966-\u097F]+|[a-z]+|&")


def _avoidable(words: list[str], i: int) -> tuple[list[str], int]:
    """Allergens (or onion, garlic) named at words[i], one or two words, and how many words that took."""
    for n in (2, 1):
        if i + n <= len(words):
            found = normalise([" ".join(words[i:i + n])])
            if found and set(found) <= AVOIDABLE:
                return found, n
    return [], 0


def _next_word(words: list[str], i: int, step: int) -> str:
    while 0 <= i < len(words) and words[i] in SKIP_NEAR_AVOID:
        i += step
    return words[i] if 0 <= i < len(words) else ""


def stated_allergens(message: str) -> list[str]:
    """Allergens the user says to avoid in this message: an allergen word with an avoid word next to it
    (a few small words like "se", "to", "bilkul" may sit between). A list shares one avoid word:
    "pyaaz lehsun bilkul nahi", "allergic to dairy and gluten". Only adds; never removes."""
    out: set[str] = set()
    for clause in CLAUSE_BREAK.split((message or "").lower()):
        words = TOKEN.findall(clause or "")
        i = 0
        while i < len(words):
            group, j = [], i
            while j < len(words):
                found, n = _avoidable(words, j)
                if not found:
                    break
                group += found
                j += n
                if j < len(words) - 1 and words[j] in JOINERS and _avoidable(words, j + 1)[0]:
                    j += 1
            if not group:
                i += 1
                continue
            if _next_word(words, i - 1, -1) in AVOID_BEFORE or _next_word(words, j, 1) in AVOID_AFTER:
                out.update(group)
            i = j
    return sorted(out)


REPEAT = re.compile(
    r"\b(same as (last time|before|last order)|(the )?same (thing |order )?again|(my|the) usual"
    r"|repeat (my |the )?(last |previous )?order|(re-?order|order) (my |the )?(last|previous) order( again)?"
    r"|(my |the )?(last|previous) order again|what i (had|ordered|got) last time"
    # Hinglish: "pichli baar wala", "wahi order", "same wala", "last time wala", "pichla order phir se"
    r"|pichh?li (baar|bar|dafa) (wala|vala|jaisa|ka|ki)|pichh?la order (phir se|fir se|dobara|again)"
    r"|wahi (order|wala)|same (wala|vala)|last time (wala|vala|jaisa))\b")


def asks_for_repeat(message: str) -> bool:
    """"Same as last time", "my usual", "repeat my last order": repeat the latest order that wasn't
    cancelled. Asking about the last order ("track my last order", "cancel my last order") doesn't count."""
    text = re.sub(r"\s+", " ", (message or "").lower()).strip()
    if re.search(r"\b(track|where|cancel|status|stop|kahan|kaha|kidhar|kab)\b", text):
        return False
    return bool(REPEAT.search(text))


ORDER_WORDS = re.compile(
    r"\b(order|get me|i want|i'?ll have|i will have|place an order|order karo|order kar do|mangwa do|mangwado"
    r"|bhej do|bhejdo|chahiye)\b")
NOT_AN_ORDER = re.compile(
    r"\b(show me|suggest|suggestions?|track|where|cancel|status|stop|kahan|kaha|kidhar|kab"
    r"|my orders?|last order|previous order|order history)\b")


def asks_to_order(message: str) -> bool:
    """An order in the user's words: "order a paneer biryani", "get me dosa", "I want idli", "I'll have the
    thali", "place an order for 2 naan", "biryani order karo", "dosa mangwa do", "thali bhej do", "biryani
    chahiye". Then the bill is shown in the same reply as the add. "Show me" and "suggest" never count, and
    neither do questions about an order ("track my order", "cancel my order"). Repeating the last order is
    handled separately (asks_for_repeat)."""
    text = re.sub(r"\s+", " ", (message or "").lower().replace("’", "'")).strip()
    if NOT_AN_ORDER.search(text):
        return False
    return bool(ORDER_WORDS.search(text))


# Not money: "within 30 minutes", "under 5 km", "for 2 people".
_NOT_MONEY = r"(?!\d|,\d|\s*(?:min|mins|minutes?|hours?|hrs?|h\b|km|kms|kilomet|people|persons?|plates?|log\b|minute))"
_AMOUNT = r"(?:₹|rs\.?|inr)?\s*(\d[\d,]*)" + _NOT_MONEY + r"\s*(?:₹|rs\.?|rupees?|inr)?"
LIMIT_BEFORE = re.compile(
    r"\b(?:under|below|within|less than|not more than|no more than|up ?to|upto|max(?:imum)?|budget(?: of| is)?)"
    r"\s+" + _AMOUNT)
LIMIT_AFTER = re.compile(_AMOUNT + r"\s*(?:se kam|ke andar|ke under|tak|or less|max)\b")


def stated_limit(message: str) -> int | None:
    """A spending limit the user wrote in this message: "under 300", "below ₹300", "within 500 rs", "up to
    1,000", "max 300", "300 se kam", "300 ke andar", "300 tak". The smallest if there are several, so the
    stricter one wins; None if there is none."""
    text = re.sub(r"\s+", " ", (message or "").lower())
    found = []
    for pattern in (LIMIT_BEFORE, LIMIT_AFTER):
        for raw in pattern.findall(text):
            digits = raw.replace(",", "")
            if digits.isdigit() and int(digits) > 0:
                found.append(int(digits))
    return min(found) if found else None


def stated_amounts(messages) -> set[int]:
    """Whole numbers the user wrote in their messages: "under 300", "₹2,000", "2000rs"."""
    out = set()
    for m in messages:
        for raw in re.findall(r"\d[\d,]*", m or ""):
            digits = raw.replace(",", "")
            if digits.isdigit():
                out.add(int(digits))
    return out
