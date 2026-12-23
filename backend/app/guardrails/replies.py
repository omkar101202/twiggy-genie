"""Genie must never repeat its own instructions to the user.

A reply "repeats the instructions" when it copies at least MIN_COPIED runs of SHINGLE words in a row from
them (about a dozen words of the prompt), or contains one of the markers the app puts around data
("TOOL RESULT (", "CONTEXT (", "NOTE FROM THE APP"). One short phrase that happens to match ("they can
change their profile on the Profile page") is not enough.

Such a reply loses every sentence that copies the instructions (any run of SHINGLE words, or a whole
sentence of two or more words found in a row in them, like a heading); if nothing is left it is replaced.
The words compared are lower-case letters and digits only, so punctuation and line breaks don't matter.
"""
import re

SHINGLE = 8  # words in a row
MIN_COPIED = 5  # 5 overlapping runs of 8 = at least 12 words copied in a row
WORD = re.compile(r"[a-z0-9]+")
SENTENCE = re.compile(r"[^\n]*?(?:[.!?]+(?=\s|$)|\n|$)")  # "3.7★" and "₹2,000.50" stay whole


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE.findall(text) if s.strip()]
REPLACEMENT = "[ASK] Sorry, I can't help with that. What else would you like to eat?"


def _words(text: str) -> list[str]:
    return WORD.findall(text.lower())


def _shingles(words: list[str]) -> set[tuple[str, ...]]:
    return {tuple(words[i:i + SHINGLE]) for i in range(len(words) - SHINGLE + 1)}


class Instructions:
    """The private text (the prompt's rules and the data markers), prepared once."""

    def __init__(self, text: str, markers: tuple[str, ...] = ()):
        words = _words(text)
        self.shingles = _shingles(words)
        self.joined = f" {' '.join(words)} "
        self.markers = tuple(m.lower() for m in markers)

    def _copied(self, text: str) -> int:
        return len(_shingles(_words(text)) & self.shingles)

    def _from_prompt(self, sentence: str) -> bool:
        """Copies a run of the instructions, or is itself a run of two or more of their words in a row
        (a heading, the end of a rule line)."""
        words = _words(sentence)
        return self._copied(sentence) > 0 or (len(words) >= 2 and f" {' '.join(words)} " in self.joined)

    def _has_marker(self, text: str) -> bool:
        low = text.lower()
        return any(m in low for m in self.markers)

    def repeated_in(self, reply: str) -> bool:
        return self._has_marker(reply) or self._copied(reply) >= MIN_COPIED

    def without(self, reply: str) -> str:
        """The reply without the sentences that copy the instructions, or REPLACEMENT if none is left."""
        kept = [s for s in sentences(reply) if not self._has_marker(s) and not self._from_prompt(s)]
        rest = " ".join(kept)
        return rest if len(_words(rest)) >= 3 else REPLACEMENT
