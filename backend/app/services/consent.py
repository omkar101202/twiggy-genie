"""When does a chat message count as a yes? Genie places or cancels an order, or replaces a cart, only after
a clear yes to the question it asked just before. This is decided here, in code, never by the model.

- A message is a clear yes when every word is from the yes-list and at least one of them is a real yes
  ("yes", "ok", "haan", "confirm", "👍") or a yes phrase ("place it", "go ahead", "kar do", "theek hai").
  So "yes, but make it two" is not a yes ("but", "make" and the number aren't on the list).
- Case, punctuation and extra spaces don't matter, and a final "please", "thanks" or "thank you" is ignored.
- Hinglish and Hindi script count too: "ha kar do", "bilkul", "ye order kar do", "हाँ"; "mat karo",
  "rehne do", "नहीं". "this", "ye" or "isko" may point at what was asked ("ye order kar do").
- A message with "mat", "nahi", "no", "not" or "but" in it is never a yes: "cancel mat karo" is a no,
  even when a cancel is waiting, and "ha but do kar do" is neither.
- `also`: words that may appear in a yes to this particular question, given by services/chat.py: the
  name of the dish being asked about ("ye thali order kar do"), or "cancel" for a cancel.
- "no", "wait", "not yet", "hold on", "nahi", "ruko", "abhi nahi" are a clear no. Anything else is neither.
- Only the user's very next message answers a pending question (services/chat.py clears it on arrival).
"""
import re

YES, NO, OTHER = "yes", "no", "other"

YES_WORDS = {"yes", "yeah", "yep", "yup", "ya", "ok", "okay", "okk", "sure", "confirm", "confirmed", "haan", "haa",
             "han", "ha", "haanji", "ji", "jee", "bilkul", "chalo", "👍", "हाँ", "हां", "हा", "जी"}
YES_PHRASES = [("place", "it"), ("place", "the", "order"), ("place", "order"), ("place", "my", "order"),
               ("go", "ahead"), ("do", "it"), ("kar", "do"), ("kardo",), ("kar", "de"), ("kar", "dijiye"),
               ("order", "karo"), ("place", "karo"), ("theek", "hai"), ("thik", "hai"),
               ("कर", "दो"), ("कर", "दीजिए"), ("ठीक", "है")]
YES_FILLER = {"please", "pls", "the", "my", "order", "it", "place", "go", "ahead", "do", "kar", "karo", "kardo",
              "hai", "theek", "thik", "now", "just", "this", "that", "ye", "yeh", "ise", "isko", "isse", "de",
              "dijiye", "abhi", "कर", "दो", "दीजिए", "ठीक", "है", "ये", "इसे", "अभी"}
NEVER_YES = {"mat", "nahi", "nahin", "na", "no", "not", "nope", "dont", "don", "but", "lekin", "magar", "wait",
             "ruko", "मत", "नहीं", "ना"}

NO_WORDS = {"no", "nope", "nah", "wait", "nahi", "nahin", "ruko", "stop", "dont", "नहीं", "रुको"}
NO_PHRASES = [("not", "yet"), ("not", "now"), ("hold", "on"), ("don", "t"), ("mat", "karo"), ("mat", "kar"),
              ("rehne", "do"), ("rehne", "dijiye"), ("मत", "करो"), ("रहने", "दो")]
NO_FILLER = {"not", "yet", "now", "hold", "on", "abhi", "mat", "karo", "kar", "don", "t", "a", "minute", "sec",
             "second", "later", "just", "please", "thanks", "cancel", "order", "it", "this", "ye", "yeh", "rehne",
             "do", "dijiye", "अभी", "मत", "करो", "रहने", "दो"}

TRAILING = {"please", "pls", "plz", "thanks", "thx"}


def words(message: str) -> list[str]:
    text = re.sub("[\U0001F3FB-\U0001F3FF\uFE0F]", "", (message or "").lower())  # skin tones, emoji variants
    text = text.replace("👍", " 👍 ")
    # Hindi script: a word's vowel signs aren't \w, so the whole Devanagari block counts as letters (not ।).
    tokens = re.findall(r"[\u0900-\u0963\u0966-\u097F]+|[^\W_]+|👍", text)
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


def classify(message: str, also: frozenset[str] = frozenset()) -> str:
    """YES, NO or OTHER for one chat message. `also`: extra words this question's yes may contain."""
    tokens = words(message)
    if not tokens:
        return OTHER
    filler = YES_FILLER | (set(also) - NEVER_YES)
    if (not set(tokens) & NEVER_YES and set(tokens) <= YES_WORDS | filler
            and (set(tokens) & YES_WORDS or _has_phrase(tokens, YES_PHRASES))):
        return YES
    if set(tokens) <= NO_WORDS | NO_FILLER and (set(tokens) & NO_WORDS or _has_phrase(tokens, NO_PHRASES)):
        return NO
    return OTHER


def is_clear_yes(message: str) -> bool:
    return classify(message) == YES
