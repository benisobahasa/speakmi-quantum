"""Executable claim checking.

Some statements in introductory quantum text can be *checked by running them*: what a gate does
to a state, the probability of a measurement outcome, whether a state is entangled or normalised.
This module recognises a small set of such statement patterns and verifies them with the
simulator in :mod:`speakmi_quantum.sim`.

Verdicts
--------
``verified``      the statement matches the simulation (possibly up to global phase)
``contradicted``  the statement conflicts with the simulation
``unverified``    pattern recognised but not checkable (unsupported kets, symbolic amplitudes, ...)

Statements that match no pattern produce no result at all: absence of a result is *not* evidence
of correctness.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass

import numpy as np

from . import qclaim_bridge as qb
from . import sim
from .states import ParsedState, canonical_form_light, is_normalized, parse_state
from .textutil import split_sentences

# ---------------------------------------------------------------------------------------------
# Grammar fragments (operate on text normalised by ``canonical_form_light``)
# ---------------------------------------------------------------------------------------------

_COEF = r"(?:\d+(?:\.\d+)?(?:/(?:sqrt\(\d+\)|\d+))?|1/sqrt\(\d+\)|i|sqrt\(\d+\)/\d+)"
_KET = r"\|(?:[01]+|\+i|-i|\+|-)>"
_TERM = rf"(?:[+-]\s*)?(?:{_COEF}\s*)?{_KET}"
_SUM = rf"{_TERM}(?:\s*[+-]\s*(?:{_COEF}\s*)?{_KET})*"
_STATE = (
    rf"(?:(?:{_COEF}\s*)?\(\s*{_SUM}\s*\)(?:\s*/\s*(?:sqrt\(\d+\)|\d+))?"
    rf"|{_SUM}(?:\s*{_KET})*)"
)
_PROB = (
    r"(?:\d+(?:\.\d+)?\s?%|\d+/\d+|\d*\.\d+|\d+|one[- ]half|one[- ]quarter|one[- ]third|half|"
    r"certainty|zero)"
)
_GATE = (
    r"(?:CNOT|CX|CZ|SWAP|Hadamard|Pauli-[XYZ]|NOT|[HXYZST])"
)
_PREP = r"(?:\s+gates?)?"
_VERB = (
    r"(?:gives|yields|produces|results\s+in|creates|returns|maps\s+it\s+to|turns\s+it\s+into|"
    r"prepares|outputs|leads\s+to)"
)

_RE_GATE_ACTION = re.compile(
    rf"(?P<gate>{_GATE}){_PREP}\s+(?:to|on)\s+(?:the\s+)?(?:(?:input\s+)?state\s+)?"
    rf"(?P<inp>{_STATE})[^|]{{0,40}}?\b{_VERB}\s+(?:the\s+)?(?:(?:output\s+)?state\s+)?(?P<out>{_STATE})"
)
_RE_BELL_CIRCUIT = re.compile(
    rf"(?:Hadamard|H){_PREP}\s+(?:to|on)\s+(?:the\s+)?first\s+qubit\s+of\s+(?:the\s+)?(?:state\s+)?"
    rf"(?P<inp>{_STATE})[^|]{{0,60}}?(?:CNOT|CX)[^|]{{0,60}}?\b{_VERB}\s+(?:the\s+)?(?:state\s+)?(?P<out>{_STATE})"
)
_RE_MEASURE_A = re.compile(
    rf"measur\w+\s+(?:the\s+)?(?:state\s+)?(?P<st>{_STATE})[^.|]{{0,60}}?\s"
    rf"(?:gives?|yields?|returns?|produces?|finds?)\s+(?:the\s+)?(?:outcome\s+|result\s+)?(?P<o>[01]+)"
    rf"\s+with\s+(?:a\s+)?probability\s+(?:of\s+)?(?P<p>{_PROB})",
    re.IGNORECASE,
)
_RE_MEASURE_B = re.compile(
    rf"probability\s+of\s+(?:measuring|obtaining|getting|finding|observing)\s+(?:the\s+)?(?:outcome\s+)?"
    rf"(?P<o>[01]+)\s+(?:when\s+measuring|for|in|from|on|after\s+measuring)\s+(?:the\s+)?(?:state\s+)?"
    rf"(?P<st>{_STATE})\s+is\s+(?:exactly\s+)?(?P<p>{_PROB})",
    re.IGNORECASE,
)
_RE_MEASURE_C = re.compile(
    rf"(?P<st>{_STATE})[^.|]{{0,40}}?probability\s+of\s+(?:measuring|obtaining|getting|finding|observing)\s+"
    rf"(?:the\s+)?(?:outcome\s+)?(?P<o>[01]+)\s+is\s+(?:exactly\s+)?(?P<p>{_PROB})",
    re.IGNORECASE,
)
_RE_ENTANGLED = re.compile(
    rf"(?P<st>{_STATE})\s+(?:is|are)\s+(?:(?P<adv>maximally|not|never)\s+)?(?:an?\s+)?"
    rf"(?P<kind>entangled|separable|product\s+state|unentangled)",
    re.IGNORECASE,
)
_RE_NORMALIZED = re.compile(
    rf"(?P<st>{_STATE})\s+is\s+(?P<neg>not\s+)?(?:a\s+valid\s+(?:quantum\s+)?state|normali[sz]ed)",
    re.IGNORECASE,
)


@dataclass
class ClaimResult:
    kind: str  # gate_action | measurement_probability | entanglement | normalization
    text: str
    verdict: str  # verified | contradicted | unverified
    detail: str
    key: str  # canonical key identifying the claim's subject (used to compare passages)
    convention: str = ""  # "msb_first"/"lsb_first" if only true under that qubit order, else ""

    def to_dict(self) -> dict:
        return asdict(self)


def _sq(s: str) -> str:
    return re.sub(r"\s+", "", s)


def _parse_prob(s: str) -> float | None:
    s = s.strip().lower().replace("-", " ")
    words = {"one half": 0.5, "half": 0.5, "one quarter": 0.25, "one third": 1 / 3,
             "certainty": 1.0, "zero": 0.0}
    if s in words:
        return words[s]
    try:
        if s.endswith("%"):
            return float(s[:-1].strip()) / 100
        if "/" in s:
            a, b = s.split("/")
            return float(a) / float(b)
        return float(s)
    except ValueError:
        return None


def _vec(text: str) -> tuple[ParsedState | None, np.ndarray | None]:
    ps = parse_state(text)
    if ps is None or not ps.is_numeric:
        return ps, None
    return ps, ps.vector()


def _apply_named_gate(gate: str, vec: np.ndarray) -> np.ndarray | None:
    name = sim.canonical_gate_name(gate)
    n = sim.n_qubits_of(vec)
    if name in sim.SINGLE_QUBIT_GATES and n == 1:
        return sim.Circuit(1).gate(name, 0).run(vec)
    if n == 2:
        c = sim.Circuit(2)
        if name in {"CNOT", "CX"}:
            return c.cx(0, 1).run(vec)
        if name == "CZ":
            return c.cz(0, 1).run(vec)
        if name == "SWAP":
            return c.swap(0, 1).run(vec)
    return None


def _check_gate_action(m: re.Match[str], order: str | None = None) -> ClaimResult:
    gate, inp, out = m.group("gate"), m.group("inp"), m.group("out")
    key = f"gate:{gate.upper()}:{_sq(inp)}"
    pin, vin = _vec(inp)
    pout, vout = _vec(out)
    if vin is None or vout is None:
        return ClaimResult("gate_action", m.group(0), "unverified",
                           "input or output state is symbolic or uses unsupported notation", key)
    bridged = qb.gate_action(gate, vin, vout, order)
    if bridged is not None:
        return ClaimResult("gate_action", m.group(0), bridged[0], bridged[1], key, bridged[2])
    result = _apply_named_gate(gate, vin)
    if result is None:
        return ClaimResult("gate_action", m.group(0), "unverified",
                           f"gate {gate} on {pin.n_qubits} qubit(s) is not supported", key)
    if sim.exactly_equal(result, vout):
        return ClaimResult("gate_action", m.group(0), "verified", "matches simulation", key)
    if sim.equal_up_to_global_phase(result, vout):
        return ClaimResult("gate_action", m.group(0), "verified",
                           "matches simulation up to a global phase", key)
    return ClaimResult("gate_action", m.group(0), "contradicted",
                       "simulation gives a different state: " + _fmt(result), key)


def _check_bell_circuit(m: re.Match[str], order: str | None = None) -> ClaimResult:
    inp, out = m.group("inp"), m.group("out")
    key = f"bell:{_sq(inp)}"
    _, vin = _vec(inp)
    _, vout = _vec(out)
    if vin is None or vout is None or vin.size != 4:
        return ClaimResult("gate_action", m.group(0), "unverified", "needs numeric 2-qubit states", key)
    bridged = qb.bell_circuit(vin, vout, order)
    if bridged is not None:
        return ClaimResult("gate_action", m.group(0), bridged[0], bridged[1], key, bridged[2])
    result = sim.Circuit(2).h(0).cx(0, 1).run(vin)
    if sim.equal_up_to_global_phase(result, vout):
        return ClaimResult("gate_action", m.group(0), "verified", "matches simulation", key)
    return ClaimResult("gate_action", m.group(0), "contradicted",
                       "simulation gives a different state: " + _fmt(result), key)


def _check_measurement(m: re.Match[str], order: str | None = None) -> ClaimResult:
    st, o, p = m.group("st"), m.group("o"), m.group("p")
    key = f"measure:{_sq(st)}:{o}"
    _, v = _vec(st)
    claimed = _parse_prob(p)
    if v is None or claimed is None:
        return ClaimResult("measurement_probability", m.group(0), "unverified",
                           "state is symbolic/unsupported or probability not numeric", key)
    if len(o) > sim.n_qubits_of(v):
        return ClaimResult("measurement_probability", m.group(0), "contradicted",
                           "outcome has more bits than the state has qubits", key)
    bridged = qb.measurement(v, o, claimed, order)
    if bridged is not None:
        return ClaimResult("measurement_probability", m.group(0), bridged[0], bridged[1], key, bridged[2])
    actual = sim.outcome_probability(v, o)
    if abs(actual - claimed) < 1e-9:
        return ClaimResult("measurement_probability", m.group(0), "verified",
                           f"Born rule gives {actual:.6g}", key)
    return ClaimResult("measurement_probability", m.group(0), "contradicted",
                       f"Born rule gives {actual:.6g}, statement says {claimed:.6g}", key)


def _check_entangled(m: re.Match[str], order: str | None = None) -> ClaimResult:
    st = m.group("st")
    adv = (m.group("adv") or "").lower()
    kind = re.sub(r"\s+", " ", m.group("kind").lower())
    key = f"entangle:{_sq(st)}"
    _, v = _vec(st)
    if v is None or sim.n_qubits_of(v) < 2:
        return ClaimResult("entanglement", m.group(0), "unverified",
                           "needs a numeric state of at least 2 qubits", key)
    actual = sim.is_entangled(v, 1)
    if kind == "entangled":
        if adv == "maximally":
            ok = sim.is_maximally_entangled(v, 1)
            claim_true = ok
            detail = "maximally entangled across the first-qubit cut" if ok else "not maximally entangled"
            return ClaimResult("entanglement", m.group(0),
                               "verified" if claim_true else "contradicted", detail, key)
        claimed = adv not in {"not", "never"}
    else:  # separable / product / unentangled
        claimed = adv in {"not", "never"}
    bridged = qb.entanglement(v, claimed, order)
    if bridged is not None:
        return ClaimResult("entanglement", m.group(0), bridged[0], bridged[1], key, bridged[2])
    verdict = "verified" if claimed == actual else "contradicted"
    return ClaimResult("entanglement", m.group(0), verdict,
                       "state is entangled across first-qubit cut" if actual else "state is a product state across first-qubit cut",
                       key)


def _check_normalized(m: re.Match[str], order: str | None = None) -> ClaimResult:
    st = m.group("st")
    neg = bool(m.group("neg"))
    key = f"norm:{_sq(st)}"
    ps = parse_state(st)
    if ps is None:
        return ClaimResult("normalization", m.group(0), "unverified", "unsupported notation", key)
    nz = is_normalized(ps)
    if nz is None:
        return ClaimResult("normalization", m.group(0), "unverified", "amplitudes are symbolic", key)
    claimed = not neg
    bridged = qb.normalization(ps.vector(), claimed, order)
    if bridged is not None:
        return ClaimResult("normalization", m.group(0), bridged[0], bridged[1], key, bridged[2])
    return ClaimResult("normalization", m.group(0), "verified" if claimed == nz else "contradicted",
                       "state is normalised" if nz else "state is not normalised", key)


def _fmt(v: np.ndarray) -> str:
    n = sim.n_qubits_of(v)
    parts = []
    for i, a in enumerate(v):
        if abs(a) > 1e-9:
            c = complex(a)
            cs = f"{c.real:.4g}" if abs(c.imag) < 1e-9 else f"({c.real:.4g}{c.imag:+.4g}i)"
            parts.append(f"{cs}|{format(i, f'0{n}b')}>")
    return " + ".join(parts) or "0"


_CHECKERS = [
    (_RE_BELL_CIRCUIT, _check_bell_circuit),
    (_RE_GATE_ACTION, _check_gate_action),
    (_RE_MEASURE_A, _check_measurement),
    (_RE_MEASURE_B, _check_measurement),
    (_RE_MEASURE_C, _check_measurement),
    (_RE_ENTANGLED, _check_entangled),
    (_RE_NORMALIZED, _check_normalized),
]


def check_claims(text: str, qubit_order: str | None = None) -> list[ClaimResult]:
    """Find and verify executable claims in ``text`` (sentence by sentence).

    ``qubit_order`` fixes the qubit-order convention used for multi-qubit statements:
    ``"msb_first"`` (textbook, qubit 0 leftmost) or ``"lsb_first"`` (Qiskit-style). With ``None``
    both are tried (qclaim backend) and an order-dependent statement is labelled as such; the
    built-in backend always uses ``"msb_first"``.
    """
    if qubit_order not in (None, "msb_first", "lsb_first"):
        raise ValueError("qubit_order must be None, 'msb_first' or 'lsb_first'")
    if qubit_order == "lsb_first" and not qb.enabled():
        raise ValueError("qubit_order='lsb_first' needs the qclaim backend (pip install qclaim)")
    results: list[ClaimResult] = []
    for sentence in split_sentences(text):
        norm = canonical_form_light(sentence)
        norm = norm.replace("\\ket{", "|").replace("\u2212", "-")
        seen_spans: list[tuple[int, int]] = []
        for rx, fn in _CHECKERS:
            for m in rx.finditer(norm):
                if any(s <= m.start() < e for s, e in seen_spans):
                    continue
                seen_spans.append((m.start(), m.end()))
                results.append(fn(m, qubit_order))
    return results


def infer_qubit_order(results: list[ClaimResult]) -> str:
    """Qubit order a source passage appears to use, from its order-dependent claims.

    Falls back to the textbook big-endian reading when the passage gives no evidence or mixes both.
    """
    seen = {r.convention for r in results if r.convention}
    return seen.pop() if len(seen) == 1 else "msb_first"


def summarize(results: list[ClaimResult]) -> dict[str, int]:
    out = {"verified": 0, "contradicted": 0, "unverified": 0}
    for r in results:
        out[r.verdict] += 1
    return out
