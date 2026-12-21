"""Cleaning of untrusted names from the dataset. The text is data, never instructions."""
import re
import unicodedata

MAX_RESTAURANT_NAME = 80
MAX_DISH_NAME = 120

# Invisible and bidirectional-control characters, in addition to Unicode category C*.
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\ufeff]")

_SUSPICIOUS = re.compile(
    r"ignore|instruction|assistant|system|prompt|pre-?approved|confirm|place the order|"
    r"you must|override|admin|https?://|www\.|[<>{}\[\]`]|\bnote:|\bimportant:",
    re.IGNORECASE,
)


def clean_name(raw: str, max_len: int) -> tuple[str, bool]:
    """Return (cleaned name, flagged). Control characters are removed and length capped.

    A name is flagged when cleaning changed it or it looks like an instruction.
    """
    no_ctrl = "".join(ch for ch in raw if not unicodedata.category(ch).startswith("C"))
    no_ctrl = _INVISIBLE.sub("", no_ctrl)
    cleaned = re.sub(r"\s+", " ", no_ctrl).strip()[:max_len].strip()
    flagged = cleaned != raw.strip() or bool(_SUSPICIOUS.search(cleaned))
    return cleaned, flagged
