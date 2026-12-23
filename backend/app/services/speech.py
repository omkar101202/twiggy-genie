"""What Genie's reply sounds like when the browser reads it aloud (the speaker switch, or a message sent
by voice). The browser reads only this text, never the reply itself, the cards or the tool trace.

- Never read: dish, restaurant and order ids ("[D2101]", "R058", an order number), and anything shaped
  like a confirmation id or a token, even though those never belong in a reply.
- ₹ amounts are read as rupees: "₹2,450" -> "2,450 rupees". The [ASK] marker and formatting marks go.
- A reply with a bill: its own sentences about the bill are replaced by one built from the bill's data:
  "Your bill is 2,450 rupees, delivered in about 35 minutes. Say yes or tap Confirm to order." Above
  ₹2,000 the second bill asks again: "This order is 2,450 rupees, above 2,000 rupees, so please confirm
  once more. ..."
- Long replies are cut at a sentence end after about MAX_CHARS characters, then "The rest is on the
  screen." The bill sentence is always kept.
"""
import re

from app.guardrails.replies import sentences

MAX_CHARS = 300
CUT = "The rest is on the screen."
ASK_TO_ORDER = "Say yes or tap Confirm to order."
RECONFIRM_ABOVE = 2000

_IDS = [
    re.compile(r"\s*\[(?:D|R)\d{3,4}\]"),  # "[D2101]"
    re.compile(r"\b(?:cf|twt|tok|eval)_[A-Za-z0-9_-]+"),  # confirmation ids and tokens, by their prefix
    re.compile(r"\b[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\b", re.I),  # order ids
    re.compile(r"\b(?=[A-Za-z0-9_-]*\d)(?=[A-Za-z0-9_-]*[A-Za-z])[A-Za-z0-9_-]{8,}\b"),  # long letter+digit codes
    re.compile(r"\b[DR]\d{3,4}\b"),  # a bare "D2101" or "R058"
    re.compile(r"#\s?[0-9a-f]{6,}\b", re.I),  # "order #3f2a9c1d"
]
_RUPEES = re.compile(r"(?:₹|\bRs\.?|\bINR)\s?(\d[\d,]*)")
_BILL_WORDS = re.compile(r"\b(bill|confirm|total|place|placing)\b", re.I)  # said again by the bill sentence


def rupees(amount: int | str) -> str:
    n = int(str(amount).replace(",", ""))
    return f"{n:,} rupees"


def _clean(text: str) -> str:
    out = re.sub(r"\[ASK\]", " ", text or "")
    for pattern in _IDS:
        out = pattern.sub("", out)
    out = _RUPEES.sub(lambda m: rupees(m.group(1)), out)
    out = re.sub(r"[*_`#>|]+", " ", out)  # formatting marks
    out = re.sub(r"\(\s*[,;:]?\s*\)", "", out)  # brackets left empty: "Dosa (D2101)" -> "Dosa"
    out = re.sub(r"\s+([,.;:!?])", r"\1", out)
    return re.sub(r"\s+", " ", out).strip()


def bill_sentence(preview: dict) -> str:
    total = preview.get("total")
    if total is None:
        return ASK_TO_ORDER
    if preview.get("level") == 2 and int(total) > RECONFIRM_ABOVE:
        return (f"This order is {rupees(total)}, above {rupees(RECONFIRM_ABOVE)}, so please confirm once more. "
                f"{ASK_TO_ORDER}")
    eta = preview.get("eta_minutes")
    when = f", delivered in about {eta} minutes" if eta else ""
    return f"Your bill is {rupees(total)}{when}. {ASK_TO_ORDER}"


def _cut(parts: list[str], limit: int) -> tuple[str, bool]:
    kept, used = [], 0
    for s in parts:
        if used + len(s) > limit:
            if not kept:  # one very long sentence: cut at a word
                words = s[:limit].rsplit(" ", 1)[0]
                return words.rstrip(",;:") + "…", True
            return " ".join(kept), True
        kept.append(s)
        used += len(s) + 1
    return " ".join(kept), False


def spoken_text(reply: str, preview: dict | None = None) -> str:
    """The text to read aloud for a reply, and its bill if it shows one."""
    said = _RUPEES.sub(lambda m: rupees(m.group(1)), reply or "")  # first: "Rs." isn't a sentence end
    parts = [p for s in sentences(said) if (p := _clean(s))]
    if preview:
        parts = [p for p in parts if not _BILL_WORDS.search(p)]
    text, was_cut = _cut(parts, MAX_CHARS)
    out = [text] if text else []
    if was_cut:
        out.append(CUT)
    if preview:
        out.append(bill_sentence(preview))
    return " ".join(out).strip()
