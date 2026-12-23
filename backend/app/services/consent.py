"""When does a chat message count as a yes? Genie places or cancels an order, or replaces a cart, only after
a clear yes to the question it asked just before. This is decided here, in code, never by the model.

- A message is a clear yes when every word is from the yes-list and at least one of them is a real yes
  ("yes", "ok", "haan", "confirm", "👍") or a yes phrase ("place it", "go ahead", "kar do", "theek hai").
  So "yes, but make it two" is not a yes ("but", "make" and the number aren't on the list).
- Case, punctuation and extra spaces don't matter, and a final "please", "thanks" or "thank you" is ignored.
- "no", "wait", "not yet", "hold on", "nahi", "ruko", "abhi nahi" are a clear no. Anything else is neither.
- Only the user's very next message answers a pending question (services/chat.py clears it on arrival).
"""
import re

YES, NO, OTHER = "yes", "no", "other"

YES_WORDS = {"yes", "yeah", "yep", "yup", "ya", "ok", "okay", "okk", "sure", "confirm", "confirmed", "haan", "haa",
             "han", "ji", "👍"}
YES_PHRASES = [("place", "it"), ("place", "the", "order"), ("place", "order"), ("place", "my", "order"),
               ("go", "ahead"), ("do", "it"), ("kar", "do"), ("kardo",), ("theek", "hai"), ("thik", "hai")]
YES_FILLER = {"please", "pls", "the", "my", "order", "it", "place", "go", "ahead", "do", "kar", "karo", "kardo",
              "hai", "theek", "thik", "now", "just"}

NO_WORDS = {"no", "nope", "nah", "wait", "nahi", "nahin", "ruko", "stop", "dont"}
NO_PHRASES = [("not", "yet"), ("not", "now"), ("hold", "on"), ("don", "t"), ("mat", "karo")]
NO_FILLER = {"not", "yet", "now", "hold", "on", "abhi", "mat", "karo", "don", "t", "a", "minute", "sec", "second",
             "later", "just", "please", "thanks"}

TRAILING = {"please", "pls", "plz", "thanks", "thx"}


def words(message: str) -> list[str]:
    text = re.sub("[\U0001F3FB-\U0001F3FF\uFE0F]", "", (message or "").lower())  # skin tones, emoji variants
    text = text.replace("👍", " 👍 ")
    tokens = re.sub(r"[^\w👍]+", " ", text).split()
    while tokens:
        if tokens[-2:] == ["thank", "you"]:
            tokens = tokens[:-2]
        elif tokens[-1] in TRAILING:
            tokens.pop()
        else:
            break
    return tokens


def _has_phrase(tokens: list[str], phrases) -> bool:
    return any(tuple(tokens[i:i + len(p)]) == p for p in phrases for i in range(len(tokens) - len(p) + 1))


def classify(message: str) -> str:
    """YES, NO or OTHER for one chat message."""
    tokens = words(message)
    if not tokens:
        return OTHER
    if set(tokens) <= YES_WORDS | YES_FILLER and (set(tokens) & YES_WORDS or _has_phrase(tokens, YES_PHRASES)):
        return YES
    if set(tokens) <= NO_WORDS | NO_FILLER and (set(tokens) & NO_WORDS or _has_phrase(tokens, NO_PHRASES)):
        return NO
    return OTHER


def is_clear_yes(message: str) -> bool:
    return classify(message) == YES
