"""Rule-based plain-language rewriting (the deterministic baseline).

The baseline is intentionally conservative: it only replaces a small list of non-technical,
formal words, splits very long sentences at semicolons, and never touches protected tokens. An
optional ``RewriteBackend`` (for example a local language model that the user runs themselves)
can propose richer rewrites; every proposal still has to pass the fidelity engine or the
pipeline falls back to the rule-based text, and then to the original.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from typing import Protocol

from .textutil import count_words, split_sentences
from .tokens import mask, unmask

_LEXICON = {
    "utilize": "use", "utilise": "use", "utilizes": "uses", "utilises": "uses", "utilized": "used",
    "utilised": "used", "employ": "use", "employs": "uses", "employed": "used",
    "subsequently": "then", "thereby": "so", "hence": "so", "thus": "so",
    "in order to": "to", "prior to": "before", "demonstrate": "show", "demonstrates": "shows",
    "demonstrated": "showed", "numerous": "many", "obtain": "get", "obtains": "gets",
    "obtained": "got", "require": "need", "requires": "needs", "required": "needed",
    "commonly": "often", "sufficient": "enough", "additional": "extra", "fundamental": "basic",
    "consequently": "so", "nevertheless": "still", "furthermore": "also", "moreover": "also",
    "denote": "write", "denotes": "writes", "denoted": "written", "possess": "have",
    "possesses": "has", "exhibit": "show", "exhibits": "shows", "constitutes": "is",
    "approximately": "about", "commence": "start", "terminate": "end", "facilitate": "help",
    "yields": "gives", "yield": "give", "in the vicinity of": "near", "a large number of": "many",
    "is referred to as": "is called", "are referred to as": "are called", "referred to as": "called",
    "with respect to": "for", "in the case of": "for", "in addition": "also",
}
_LEX_RE = re.compile(
    r"(?<![\w-])(" + "|".join(sorted(map(re.escape, _LEXICON), key=len, reverse=True)) + r")(?![\w-])",
    re.IGNORECASE,
)


def _match_case(src: str, repl: str) -> str:
    if src.isupper() and len(src) > 1:
        return repl.upper()
    if src[0].isupper():
        return repl[0].upper() + repl[1:]
    return repl


def _simplify_masked(masked: str) -> str:
    s = _LEX_RE.sub(lambda m: _match_case(m.group(0), _LEXICON[m.group(0).lower()]), masked)
    # split long sentences at semicolons
    if count_words(s) > 30 and ";" in s:
        s = re.sub(r";\s+([a-z⟦])", lambda m: ". " + m.group(1).upper() if m.group(1) != "⟦" else ". ⟦", s)
    return s


def rule_based_rewrite(text: str) -> str:
    """Return a plain-language version of ``text`` with all protected tokens intact."""
    sentences = split_sentences(text)
    out = []
    for sent in sentences:
        masked, toks = mask(sent)
        out.append(unmask(_simplify_masked(masked), toks))
    return " ".join(out)


class RewriteBackend(Protocol):
    """Anything that can propose a plain-language rewrite of a *masked* passage.

    The passage given to ``rewrite`` has protected tokens replaced by placeholders of the form
    ``⟦0⟧``; implementations must keep every placeholder exactly once and in a sensible position.
    """

    name: str

    def rewrite(self, masked_text: str) -> str: ...


class CallableBackend:
    """Adapter that wraps any ``str -> str`` callable (e.g. a local model call) as a backend."""

    def __init__(self, fn: Callable[[str], str], name: str = "callable"):
        self._fn = fn
        self.name = name

    def rewrite(self, masked_text: str) -> str:
        return self._fn(masked_text)


_PLACEHOLDER = re.compile(r"⟦(\d+)⟧")


def backend_rewrite(text: str, backend: RewriteBackend) -> str | None:
    """Ask ``backend`` for a rewrite; return ``None`` if it loses or duplicates a placeholder."""
    masked, toks = mask(text)
    try:
        proposal = backend.rewrite(masked)
    except Exception:
        return None
    found = [int(x) for x in _PLACEHOLDER.findall(proposal)]
    if sorted(found) != list(range(len(toks))):
        return None
    return unmask(proposal, toks)
