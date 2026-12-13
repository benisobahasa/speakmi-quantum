"""Small text helpers: sentence splitting and an English readability estimate."""

from __future__ import annotations

import re

_ABBREV = ["e.g.", "i.e.", "et al.", "cf.", "vs.", "Fig.", "Eq.", "Eqs.", "approx.", "No."]
_SPLIT_RE = re.compile(r"(?<=[.!?])\s+(?=[A-Z“\"(\[|⟨<])")


def split_sentences(text: str) -> list[str]:
    protected = text
    for i, ab in enumerate(_ABBREV):
        protected = protected.replace(ab, ab.replace(".", f"\u2024{i}\u2024"))
    parts = _SPLIT_RE.split(protected.strip())
    out = []
    for p in parts:
        p = re.sub(r"\u2024\d+\u2024", ".", p).strip()
        if p:
            out.append(p)
    return out


def count_words(text: str) -> int:
    return len(re.findall(r"[A-Za-z][A-Za-z'’-]*", text))


def _syllables(word: str) -> int:
    w = re.sub(r"[^a-z]", "", word.lower())
    if not w:
        return 0
    if len(w) <= 3:
        return 1
    w = re.sub(r"(?:[^laeiouy]es|ed|[^laeiouy]e)$", "", w)
    w = re.sub(r"^y", "", w)
    groups = re.findall(r"[aeiouy]{1,2}", w)
    return max(1, len(groups))


def flesch_reading_ease(text: str) -> float:
    """Flesch Reading Ease with a heuristic syllable counter (English only, rough)."""
    sentences = max(1, len(split_sentences(text)))
    words = re.findall(r"[A-Za-z][A-Za-z'’-]*", text)
    if not words:
        return 100.0
    syll = sum(_syllables(w) for w in words)
    return 206.835 - 1.015 * (len(words) / sentences) - 84.6 * (syll / len(words))


def avg_sentence_length(text: str) -> float:
    s = split_sentences(text)
    return 0.0 if not s else sum(count_words(x) for x in s) / len(s)
