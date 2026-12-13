"""Structural checks on mathematical expressions (SymPy-backed, deliberately conservative)."""

from __future__ import annotations

import sympy as sp

from .states import ParsedState, parse_state, split_equation
from .tokens import ProtectedToken, canonical_form


def _states_equal(a: ParsedState, b: ParsedState) -> bool:
    if a.n_qubits != b.n_qubits or set(a.amplitudes) != set(b.amplitudes):
        return False
    return all(sp.simplify(a.amplitudes[k] - b.amplitudes[k]) == 0 for k in a.amplitudes)


def expressions_equivalent(a: str, b: str) -> bool | None:
    """True/False when decidable for the supported grammar, ``None`` when not decidable."""
    if canonical_form(a) == canonical_form(b):
        return True
    pa, pb = parse_state(a), parse_state(b)
    if pa is not None and pb is not None:
        return _states_equal(pa, pb)
    return None


def equation_changes(original_eq: ProtectedToken, transformed_eqs: list[ProtectedToken]) -> list[str]:
    """Report transformed equations with the same left-hand side but a different right-hand side."""
    sides = split_equation(original_eq.text)
    if sides is None:
        return []
    lhs, rhs = sides
    problems = []
    for t in transformed_eqs:
        ts = split_equation(t.text)
        if ts is None:
            continue
        tl, tr = ts
        if canonical_form(tl) == canonical_form(lhs):
            eq = expressions_equivalent(rhs, tr)
            if eq is False or (eq is None and canonical_form(rhs) != canonical_form(tr)):
                problems.append(f"'{original_eq.text}' became '{t.text}'")
    return problems


def numeric_state_normalization(expr_text: str) -> tuple[bool, float] | None:
    """(is_normalised, norm_squared) for a numeric supported state, else ``None``."""
    ps = parse_state(expr_text)
    if ps is None or not ps.is_numeric:
        return None
    n2 = float(sp.N(ps.norm_squared()))
    return abs(n2 - 1.0) < 1e-9, n2
