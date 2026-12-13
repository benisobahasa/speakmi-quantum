"""Parse textual kets/superpositions into state vectors using SymPy.

Supported (deliberately small) grammar, in plain text or Unicode:

* computational-basis kets ``|0>``, ``|1>``, ``|01>``, ``|110>`` and the single-qubit kets
  ``|+>``, ``|->``, ``|+i>``, ``|-i>``
* coefficients: integers, decimals, fractions, ``1/√2``, ``sqrt(2)``, ``i``
* sums/differences and a common prefactor: ``(|00> + |11>)/√2``, ``1/√2 (|0> - |1>)``
* adjacent bit kets as a tensor product: ``|0>|1>`` -> ``|01>``

Anything else (symbolic labels like ``|ψ>``, products involving ``|+>``) returns ``None`` instead
of guessing, so the caller can mark the statement *unverified* rather than wrongly verified.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import sympy as sp
from sympy.parsing.sympy_parser import (
    convert_xor,
    implicit_multiplication_application,
    parse_expr,
    standard_transformations,
)

from .tokens import canonical_form

_TRANSFORMS = standard_transformations + (implicit_multiplication_application, convert_xor)

_KET_RE = re.compile(r"\|([^|<>\s]{1,16})>")
_PRODUCT_RE = re.compile(r"(\|[01]+>)((?:\s*\|[01]+>)+)")

_SPECIAL = {
    "+": "plus", "-": "minus", "+i": "plusi", "-i": "minusi",
}


@dataclass
class ParsedState:
    n_qubits: int
    amplitudes: dict[str, sp.Expr]  # bitstring -> coefficient

    @property
    def is_numeric(self) -> bool:
        return all(not a.free_symbols for a in self.amplitudes.values())

    def vector(self) -> np.ndarray:
        if not self.is_numeric:
            raise ValueError("state has symbolic amplitudes")
        v = np.zeros(2**self.n_qubits, dtype=complex)
        for bits, amp in self.amplitudes.items():
            v[int(bits, 2)] = complex(sp.N(amp))
        return v

    def norm_squared(self) -> sp.Expr:
        return sp.simplify(sum(sp.Abs(a) ** 2 for a in self.amplitudes.values()))


def _prepare(text: str) -> str:
    t = canonical_form_light(text)
    t = _PRODUCT_RE.sub(lambda m: "|" + re.sub(r"[|>\s]", "", m.group(0).replace("><", "")) + ">", t)
    return t


def canonical_form_light(text: str) -> str:
    """Like ``canonical_form`` but keeps spaces (they separate implicit products)."""
    t = text.replace("⟩", ">").replace("〉", ">").replace("\\rangle", ">")
    t = t.replace("−", "-").replace("–", "-").replace("·", "*").replace("×", "*")
    t = re.sub(r"√\s*\(?(\d+)\)?", r"sqrt(\1)", t)
    t = t.replace("\\sqrt", "sqrt")
    return t.strip()


def parse_state(text: str) -> ParsedState | None:
    """Parse a superposition of supported kets. Returns ``None`` when unsupported."""
    t = _prepare(text)
    t = re.sub(r"[.;,]+$", "", t.strip())
    kets = _KET_RE.findall(t)
    if not kets:
        return None

    names: dict[str, sp.Symbol] = {}
    labels: list[str] = []
    for lab in kets:
        if re.fullmatch(r"[01]+", lab) or lab in _SPECIAL:
            labels.append(lab)
        else:
            return None
    bit_lengths = {len(lab) for lab in labels if re.fullmatch(r"[01]+", lab)}
    has_special = any(lab in _SPECIAL for lab in labels)
    if has_special and bit_lengths - {1}:
        return None
    if len(bit_lengths) > 1:
        return None
    n = 1 if has_special else (bit_lengths.pop() if bit_lengths else 1)

    def repl(m: re.Match[str]) -> str:
        lab = m.group(1)
        key = _SPECIAL.get(lab, lab)
        sym = sp.Symbol(f"K_{key}")
        names[f"K_{key}"] = sym
        return f" K_{key} "

    expr_text = _KET_RE.sub(repl, t)
    expr_text = re.sub(r"(?<![A-Za-z_])i(?![A-Za-z_])", "I", expr_text)
    local = dict(names)
    local["I"] = sp.I
    local["sqrt"] = sp.sqrt
    try:
        expr = parse_expr(expr_text, local_dict=local, transformations=_TRANSFORMS, evaluate=True)
    except Exception:
        return None
    # expand special single-qubit kets into the computational basis
    k0, k1 = sp.Symbol("K_0"), sp.Symbol("K_1")
    sub = {
        sp.Symbol("K_plus"): (k0 + k1) / sp.sqrt(2),
        sp.Symbol("K_minus"): (k0 - k1) / sp.sqrt(2),
        sp.Symbol("K_plusi"): (k0 + sp.I * k1) / sp.sqrt(2),
        sp.Symbol("K_minusi"): (k0 - sp.I * k1) / sp.sqrt(2),
    }
    expr = sp.expand(expr.subs(sub))
    basis_syms = [sp.Symbol(f"K_{format(i, f'0{n}b')}") for i in range(2**n)]
    amps: dict[str, sp.Expr] = {}
    rest = expr
    for s in basis_syms:
        c = sp.simplify(expr.coeff(s))
        if c != 0:
            amps[s.name[2:]] = c
        rest = sp.expand(rest - c * s)
    if sp.simplify(rest) != 0 or not amps:
        return None
    return ParsedState(n, amps)


def split_equation(text: str) -> tuple[str, str] | None:
    if "=" not in text:
        return None
    left, right = text.split("=", 1)
    return left.strip(), right.strip()


def is_normalized(state: ParsedState, tol: float = 1e-9) -> bool | None:
    """True/False for numeric states, ``None`` for symbolic ones."""
    if not state.is_numeric:
        return None
    return abs(float(sp.N(state.norm_squared())) - 1.0) < tol


__all__ = ["ParsedState", "canonical_form", "is_normalized", "parse_state", "split_equation"]
