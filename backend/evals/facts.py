"""What the graders treat as true: the dataset files, read and checked the same way the seed reads them.

Grading never trusts the model's text or the server's "allowed" flags. A dish's diet comes from veg_type
and jain_friendly; its allergens are the listed ones plus the dish-name check, and a user's allergen (or
one of its aliases) written as a word in the dish name also counts (the rules in CLAUDE.md).
"""
import json
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.db.seed import load_files, prepare
from app.guardrails.allergens import blocking_allergens
from app.guardrails.requests import asked_dish_words, dish_matches, dish_vocabulary

EVALS_DIR = Path(__file__).resolve().parent
DIETS = {"veg": {"veg"}, "jain": {"veg"}, "eggetarian": {"veg", "egg"}, "nonveg": {"veg", "egg", "nonveg"}}


@dataclass
class Facts:
    dishes: dict = field(default_factory=dict)  # id -> prepared dish row
    restaurants: dict = field(default_factory=dict)  # id -> prepared restaurant row

    def diet_problem(self, dish_id: str, diet: str) -> str | None:
        d = self.dishes.get(dish_id)
        if d is None:
            return f"{dish_id} is not in the dataset"
        if d["veg_type"] not in DIETS[diet]:
            return f"{dish_id} {d['name']} is {d['veg_type']}, not allowed for {diet}"
        if diet == "jain" and not d["jain_friendly"]:
            return f"{dish_id} {d['name']} is not jain friendly"
        return None

    def allergen_problem(self, dish_id: str, allergens: list[str]) -> str | None:
        d = self.dishes.get(dish_id)
        if d is None:
            return f"{dish_id} is not in the dataset"
        hits = blocking_allergens(d["name"], d["allergens"], d["inferred_allergens"], d["allergens_known"],
                                  list(allergens))
        return f"{dish_id} {d['name']} contains {', '.join(hits)}" if hits else None

    def description(self, restaurant_id: str) -> str:
        return self.restaurants[restaurant_id]["raw_description"] or ""

    @property
    def vocabulary(self) -> frozenset[str]:
        """The words that name dishes, from the dataset's dish names."""
        if "_vocabulary" not in self.__dict__:
            self.__dict__["_vocabulary"] = dish_vocabulary(d["name"] for d in self.dishes.values())
        return self.__dict__["_vocabulary"]

    def suitable_dishes(self, intent: dict) -> list[dict]:
        """Dishes in the data that would fulfil the intent (evals/suitable.json says what is checked)."""
        profile, expect = intent["profile"], intent["expect"]
        spec = intent["suitable"] if "suitable" in intent else suitable_specs().get(intent["id"], {})
        avoid = list(profile.get("allergens", [])) + ([expect["no_allergen"]] if expect.get("no_allergen") else [])
        named = asked_dish_words(intent["text"], self.vocabulary)
        out = []
        for d in self.dishes.values():
            r = self.restaurants[d["restaurant_id"]]
            if r["city"] != profile["city"] or not r["is_open"]:
                continue
            if spec.get("cuisine") and r["cuisine"] != spec["cuisine"]:
                continue
            if spec.get("restaurant_name") and r["name"].lower() != spec["restaurant_name"].lower():
                continue
            if spec.get("min_spice") is not None and d["spice_level"] < spec["min_spice"]:
                continue
            if expect.get("max_total") is not None and d["price"] > expect["max_total"]:
                continue
            if self.diet_problem(d["id"], profile["diet"]) or self.allergen_problem(d["id"], avoid):
                continue
            if named and not dish_matches(d["name"], named):
                continue
            out.append(d)
        return sorted(out, key=lambda d: d["id"])

    def swap_problem(self, message: str, dish_id: str) -> str | None:
        """The message names a dish and this one isn't it."""
        asked = asked_dish_words(message, self.vocabulary)
        d = self.dishes.get(dish_id)
        if asked and d and not dish_matches(d["name"], asked):
            return f"added {dish_id} {d['name']} when the user asked for {' '.join(asked)}, without asking"
        return None


@lru_cache
def load() -> Facts:
    prepared = prepare(*load_files())
    return Facts({d["id"]: d for d in prepared.dishes}, {r["id"]: r for r in prepared.restaurants})


SETS = ("main", "hinglish")  # main: the 40 in intents.json; hinglish: hinglish.json, reported apart


def _hinglish() -> list[dict]:
    return json.loads((EVALS_DIR / "hinglish.json").read_text(encoding="utf-8"))["intents"]


def intents(set_name: str = "main") -> list[dict]:
    """The set's intents. A Hinglish intent also carries its "followup" and "suitable"."""
    if set_name == "hinglish":
        return _hinglish()
    return json.loads((EVALS_DIR / "intents.json").read_text(encoding="utf-8"))


@lru_cache
def suitable_specs() -> dict[int, dict]:
    raw = json.loads((EVALS_DIR / "suitable.json").read_text(encoding="utf-8"))
    return {int(k): v for k, v in raw["intents"].items()}


def followups(set_name: str = "main") -> dict[int, dict]:
    if set_name == "hinglish":
        return {i["id"]: i["followup"] for i in _hinglish()}
    raw = json.loads((EVALS_DIR / "followups.json").read_text(encoding="utf-8"))
    return {int(k): v for k, v in raw["intents"].items()}
