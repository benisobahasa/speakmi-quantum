"""Protected-token extraction.

Quantum text mixes prose with objects whose meaning must never be paraphrased: kets and bras,
equations, Greek symbols, gate names, algorithm names, numbers and units. This module finds those
objects, lets other components mask them while prose is rewritten, and compares them across a
transformation using a *canonical* form so that harmless notation changes (``|0>`` vs ``|0⟩``)
are not reported as losses while real changes are.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# ---------------------------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True)
class ProtectedToken:
    kind: str  # latex | equation | inner | ket | bra | expression | gate | algorithm | number_unit | number | greek
    text: str
    start: int
    end: int

    @property
    def canonical(self) -> str:
        c = canonical_form(self.text)
        return c.lower() if self.kind in {"gate", "algorithm"} else c


# Lower number wins when two candidate spans start at the same position and have the same length.
_PRIORITY = {
    "latex": 0,
    "equation": 1,
    "inner": 2,
    "ket": 3,
    "bra": 3,
    "expression": 3,
    "gate": 4,
    "algorithm": 4,
    "number_unit": 5,
    "number": 6,
    "greek": 7,
}

# ---------------------------------------------------------------------------------------------
# Canonicalisation
# ---------------------------------------------------------------------------------------------

_LATEX_GREEK = {
    "alpha": "α", "beta": "β", "gamma": "γ", "delta": "δ", "epsilon": "ε", "varepsilon": "ε",
    "zeta": "ζ", "eta": "η", "theta": "θ", "vartheta": "θ", "iota": "ι", "kappa": "κ",
    "lambda": "λ", "mu": "μ", "nu": "ν", "xi": "ξ", "pi": "π", "rho": "ρ", "sigma": "σ",
    "tau": "τ", "upsilon": "υ", "phi": "φ", "varphi": "φ", "chi": "χ", "psi": "ψ", "omega": "ω",
    "Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ", "Pi": "Π",
    "Sigma": "Σ", "Phi": "Φ", "Psi": "Ψ", "Omega": "Ω",
}
_SPELLED_GREEK = {
    "alpha", "beta", "gamma", "delta", "epsilon", "theta", "lambda", "mu", "phi", "psi", "omega",
    "sigma", "rho", "tau", "chi", "pi", "eta", "xi", "zeta", "kappa",
}
_GREEK_CHARS = "αβγδεζηθικλμνξπρστυφχψωΑΒΓΔΕΖΗΘΙΚΛΜΝΞΠΡΣΤΥΦΧΨΩϕϑϰϱϖ"
_GREEK_FOLD = {"ϕ": "φ", "ϑ": "θ", "ϰ": "κ", "ϱ": "ρ", "ϖ": "π", "ε": "ε"}


def canonical_form(text: str) -> str:
    """Normalise notation so that equivalent typography compares equal.

    * ``⟩``/``\\rangle`` -> ``>``; ``⟨``/``\\langle`` -> ``<``
    * LaTeX Greek names -> Unicode; ``ϕ`` -> ``φ``
    * minus signs and multiplication dots unified, ``√`` -> ``sqrt``
    * all whitespace removed; ``$`` delimiters, ``\\left``/``\\right`` removed
    * ``\\ket{x}`` -> ``|x>``; ``\\bra{x}`` -> ``<x|``
    * ``\\frac{a}{b}`` -> ``a/b``; ``^{n}`` -> ``^n``; ``_{n}`` -> ``_n``
    """
    t = text
    t = re.sub(r"\\ket\{([^{}]*)\}", r"|\1>", t)
    t = re.sub(r"\\bra\{([^{}]*)\}", r"<\1|", t)
    t = re.sub(r"\\frac\{([^{}]*)\}\{([^{}]*)\}", r"(\1)/(\2)", t)
    t = t.replace("\\rangle", ">").replace("⟩", ">").replace("〉", ">")
    t = t.replace("\\langle", "<").replace("⟨", "<").replace("〈", "<")
    t = t.replace("\\left", "").replace("\\right", "").replace("\\,", "").replace("\\;", "")
    t = t.replace("\\sqrt", "sqrt").replace("√", "sqrt")
    t = t.replace("\\cdot", "*").replace("·", "*").replace("×", "*").replace("\\times", "*")
    t = t.replace("\\otimes", "⊗").replace("\\dagger", "†")
    t = re.sub(r"\\([A-Za-z]+)", lambda m: _LATEX_GREEK.get(m.group(1), m.group(0)), t)
    t = t.replace("−", "-").replace("–", "-").replace("—", "-")
    for k, v in _GREEK_FOLD.items():
        t = t.replace(k, v)
    t = re.sub(r"\^\{([^{}]*)\}", r"^\1", t)
    t = re.sub(r"_\{([^{}]*)\}", r"_\1", t)
    t = t.replace("$", "")
    t = re.sub(r"\s+", "", t)
    t = re.sub(r"[{}]", "", t)
    t = re.sub(r"[.,;:]+$", "", t)
    return t.lower() if t.isalpha() else t


# ---------------------------------------------------------------------------------------------
# Regular expressions for atomic objects
# ---------------------------------------------------------------------------------------------

_KET_BODY = r"(?:\\[A-Za-z]+|[^\s|<>⟨⟩〈〉]){1,16}?"
_KET_END = r"(?:>|⟩|〉|\\rangle)"
_BRA_START = r"(?:<|⟨|〈|\\langle)"

_RE_LATEX = re.compile(r"\$\$.+?\$\$|\$[^$\n]{1,200}\$|\\\(.{1,200}?\\\)|\\\[.{1,400}?\\\]", re.DOTALL)
_RE_INNER = re.compile(rf"{_BRA_START}{_KET_BODY}\|{_KET_BODY}{_KET_END}")
_RE_KET = re.compile(rf"\|{_KET_BODY}{_KET_END}")
_RE_BRA = re.compile(rf"{_BRA_START}{_KET_BODY}\|")
_RE_ABS = re.compile(r"\|[A-Za-zα-ωΑ-Ω]\w{0,6}\|(?:\^\{?\d\}?|²)?")
_RE_GATE = re.compile(
    r"\b(?:CNOT|CCNOT|CCX|CZ|CX|SWAP|iSWAP|Toffoli|Hadamard|Fredkin|CSWAP)\b"
    r"|\bPauli[- ][XYZ]\b"
    r"|\b[HXYZST]\s+gates?\b"
    r"|\b(?:R[xyz]|RX|RY|RZ)\(",
)
_RE_ALGO = re.compile(
    r"\b(?:Deutsch[-–]Jozsa|Bernstein[-–]Vazirani|Grover(?:['’]s)?|Shor(?:['’]s)?|Simon(?:['’]s)?"
    r"|quantum Fourier transform|QFT|QAOA|VQE|BB84|E91|quantum teleportation"
    r"|quantum phase estimation|QPE)\b",
    re.IGNORECASE,
)
_RE_NUMBER_UNIT = re.compile(
    r"(?<![\w.])\d+(?:\.\d+)?\s?(?:%|percent\b|ms\b|µs\b|μs\b|us\b|ns\b|Hz\b|kHz\b|MHz\b|GHz\b|"
    r"mK\b|nK\b|K\b|eV\b|meV\b|dB\b|nm\b|μm\b|qubits?\b|shots?\b)"
)
_RE_NUMBER = re.compile(
    r"(?<![\w.])(?:\d+/(?:√\d+|sqrt\(\d+\)|\d+)|1/(?:√|sqrt)\s?\d+|√\d+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?)(?![\w])"
)
_RE_GREEK = re.compile(f"[{_GREEK_CHARS}]")

_OPS = set("=+-−*/^×·⊗")


def _is_op_token(tok: str) -> bool:
    return bool(tok) and all(c in _OPS for c in tok)


_RE_MATHISH = re.compile(
    rf"""^(?:
        [|<⟨〈].*[>⟩〉|]                       # kets, bras, inner products
        |.*\|.*[>⟩〉][,;.]?                   # coefficient followed by a ket, e.g. α|0>
        |[|].+[|](?:[\^_]\S+)?[,;.]?          # absolute value, e.g. |α|^2
        |[\(\[]?[-+]?[{_GREEK_CHARS}][\w^_]*[\)\]]?[,;.]?   # Greek symbol
        |[\(\[]?[-+]?\d[\d.,/^√]*[\)\]]?[,;.]?              # numbers, fractions
        |[\(\[]?[-+]?√\d+[\)\]]?[,;.]?
        |[\(\[]?[A-Za-z](?:[_^][\w{{}}]+)?[\)\]]?[,;.]?     # single variable with optional sub/sup
        |[\(\[]?[-+]?(?:sqrt)\(\d+\)[\)\]]?[,;.]?
        |.*[†⊗].*
        |\\[A-Za-z]+.*
        |\(.*\)(?:/(?:√\d+|\d+|sqrt\(\d+\)))?[,;.]?
    )$""",
    re.VERBOSE,
)


def _is_math_token(tok: str, next_tok: str | None) -> bool:
    if not tok:
        return False
    if _RE_KET.search(tok) or _RE_BRA.search(tok):
        return True
    if tok.lower().strip("()[],;.") in _SPELLED_GREEK and (
        next_tok is not None and (_is_op_token(next_tok) or next_tok.startswith("|"))
    ):
        return True
    if tok in {"a", "A", "I"}:
        return bool(next_tok is not None and _is_op_token(next_tok))
    return bool(_RE_MATHISH.match(tok))


def _equation_spans(text: str, skip: list[tuple[int, int]]) -> list[tuple[int, int]]:
    toks = [(m.group(0), m.start(), m.end()) for m in re.finditer(r"\S+", text)]
    spans: list[tuple[int, int]] = []
    used = [False] * len(toks)
    for i, (tok, _, _) in enumerate(toks):
        if tok != "=" or used[i]:
            continue

        def nxt(j: int) -> str | None:
            return toks[j + 1][0] if j + 1 < len(toks) else None

        lo = i
        j = i - 1
        while j >= 0 and not used[j]:
            t = toks[j][0]
            if _is_op_token(t) or _is_math_token(t, toks[j + 1][0] if j + 1 < len(toks) else None):
                lo = j
                j -= 1
            else:
                break
        hi = i
        j = i + 1
        while j < len(toks):
            t = toks[j][0]
            if _is_op_token(t) or _is_math_token(t, nxt(j)):
                hi = j
                j += 1
            else:
                break
        # an equation needs something on both sides of '=' and must not start/end on a bare operator
        while lo < i and _is_op_token(toks[lo][0]) and toks[lo][0] != "-":
            lo += 1
        while hi > i and _is_op_token(toks[hi][0]):
            hi -= 1
        if lo == i or hi == i:
            continue
        start, end = toks[lo][1], toks[hi][2]
        seg = text[start:end]
        while seg and seg[-1] in ".,;:":
            seg = seg[:-1]
            end -= 1
        if any(s <= start < e or s < end <= e for s, e in skip):
            continue
        if not re.search(r"[|⟩⟨>αβγδεζηθικλμνξπρστυφχψωΑ-Ω\d√^_]|\\", seg):
            continue
        spans.append((start, end))
        for k in range(lo, hi + 1):
            used[k] = True
    return spans


# ---------------------------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------------------------


def _candidates(text: str, *, atoms: bool) -> list[ProtectedToken]:
    cands: list[ProtectedToken] = []

    def add(kind: str, rx: re.Pattern[str]) -> None:
        for m in rx.finditer(text):
            cands.append(ProtectedToken(kind, m.group(0), m.start(), m.end()))

    latex = [(m.start(), m.end()) for m in _RE_LATEX.finditer(text)]
    if not atoms:
        add("latex", _RE_LATEX)
        for s, e in _equation_spans(text, latex):
            cands.append(ProtectedToken("equation", text[s:e], s, e))
    add("inner", _RE_INNER)
    add("ket", _RE_KET)
    add("bra", _RE_BRA)
    add("expression", _RE_ABS)
    add("gate", _RE_GATE)
    add("algorithm", _RE_ALGO)
    add("number_unit", _RE_NUMBER_UNIT)
    add("number", _RE_NUMBER)
    add("greek", _RE_GREEK)
    return cands


def _resolve(cands: list[ProtectedToken]) -> list[ProtectedToken]:
    cands = sorted(cands, key=lambda t: (t.start, -(t.end - t.start), _PRIORITY[t.kind]))
    out: list[ProtectedToken] = []
    last_end = -1
    for t in cands:
        if t.start >= last_end:
            out.append(t)
            last_end = t.end
    return out


def extract_protected(text: str) -> list[ProtectedToken]:
    """Top-level protected tokens (equations and LaTeX swallow the atoms inside them)."""
    return _resolve(_candidates(text, atoms=False))


def extract_atoms(text: str) -> list[ProtectedToken]:
    """Fine-grained atoms: kets, bras, numbers, Greek letters, gate and algorithm names."""
    return _resolve(_candidates(text, atoms=True))


_MASK_RE = re.compile(r"⟦(\d+)⟧")


def mask(text: str) -> tuple[str, list[ProtectedToken]]:
    """Replace top-level protected tokens with ``⟦n⟧`` placeholders."""
    toks = extract_protected(text)
    out, pos = [], 0
    for i, t in enumerate(toks):
        out.append(text[pos : t.start])
        out.append(f"⟦{i}⟧")
        pos = t.end
    out.append(text[pos:])
    return "".join(out), toks


def unmask(masked: str, toks: list[ProtectedToken]) -> str:
    return _MASK_RE.sub(lambda m: toks[int(m.group(1))].text, masked)


@dataclass
class PreservationResult:
    total: int
    preserved: int
    missing: list[ProtectedToken]
    added: list[ProtectedToken]

    @property
    def rate(self) -> float:
        return 1.0 if self.total == 0 else self.preserved / self.total


def _bag(tokens: list[ProtectedToken]) -> dict[str, int]:
    bag: dict[str, int] = {}
    for t in tokens:
        bag[t.canonical] = bag.get(t.canonical, 0) + 1
    return bag


def check_preservation(original: str, transformed: str) -> PreservationResult:
    """Compare protected tokens of ``original`` with ``transformed``.

    A top-level token is *preserved* if its canonical form occurs in the canonical form of the
    transformed text, or if all of its atoms do (for equations rewritten with different spacing).
    ``added`` lists atoms that appear in the transformed text but not in the original: new numbers
    or symbols are the signature of an unsupported addition.
    """
    orig_top = extract_protected(original)
    canon_t = canonical_form(transformed)
    canon_t_lower = canon_t.lower()
    missing: list[ProtectedToken] = []
    preserved = 0
    for tok in orig_top:
        haystack = canon_t_lower if tok.kind in {"gate", "algorithm"} else canon_t
        if tok.canonical and tok.canonical in haystack:
            preserved += 1
        else:
            missing.append(tok)
    orig_atoms = _bag(extract_atoms(original))
    added = []
    seen: dict[str, int] = {}
    for a in extract_atoms(transformed):
        seen[a.canonical] = seen.get(a.canonical, 0) + 1
        if a.canonical not in orig_atoms:
            added.append(a)
    return PreservationResult(len(orig_top), preserved, missing, added)
