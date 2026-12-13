"""Optional verification backend: the standalone ``qclaim`` library.

SpeakMi Quantum still *finds* executable statements in prose (``claims.py``). This module hands
the statements that ``qclaim`` supports over to it, so that they are checked by the reusable,
convention-aware verifier instead of the built-in simulator.

What ``qclaim`` adds over the built-in checks
---------------------------------------------
* qubit-order conventions: a multi-qubit statement that only holds under Qiskit's little-endian
  order is reported as order-dependent instead of being wrongly called contradicted;
* amplitude-versus-probability confusion in measurement statements is named explicitly.

Scope and fall-backs
--------------------
``qclaim`` handles up to 4 qubits and normalised states. Anything else (more qubits, unnormalised
states, partial-register outcomes, "maximally entangled", more than 2 qubits for entanglement)
returns ``None`` here, and the caller uses the built-in checker exactly as in v0.1.0.

Selecting the backend
---------------------
``SPEAKMI_QUANTUM_CLAIM_BACKEND`` = ``auto`` (default: qclaim if importable), ``qclaim``
(fail loudly if it is missing) or ``builtin``.
"""

from __future__ import annotations

import os

import numpy as np

from . import sim

try:  # pragma: no cover - exercised through backend selection tests
    import qclaim as _qclaim
    from qclaim import Claim, Verdict
    from qclaim import verify as _verify

    _IMPORT_ERROR: Exception | None = None
except ImportError as exc:  # pragma: no cover
    _qclaim = None
    _IMPORT_ERROR = exc

MAX_QUBITS = 4
_NORM_TOL = 1e-8
_QCLAIM_1Q = {"I", "X", "Y", "Z", "H", "S", "T"}
_QCLAIM_2Q = {"CNOT": "cx", "CX": "cx", "CZ": "cz", "SWAP": "swap"}


def available() -> bool:
    return _qclaim is not None


def backend_name() -> str:
    """Name of the backend that ``claims.check_claims`` will use right now."""
    return "qclaim " + _qclaim.__version__ if enabled() else "builtin"


def enabled() -> bool:
    choice = os.environ.get("SPEAKMI_QUANTUM_CLAIM_BACKEND", "auto").strip().lower()
    if choice == "builtin":
        return False
    if choice == "qclaim":
        if not available():
            raise RuntimeError(
                "SPEAKMI_QUANTUM_CLAIM_BACKEND=qclaim but the qclaim package is not installed"
            ) from _IMPORT_ERROR
        return True
    if choice == "auto":
        return available()
    raise ValueError(f"unknown SPEAKMI_QUANTUM_CLAIM_BACKEND value {choice!r}")


# ------------------------------------------------------------------ helpers

def _spec(vec: np.ndarray) -> dict[str, list[float]]:
    n = sim.n_qubits_of(vec)
    return {format(i, f"0{n}b"): [float(a.real), float(a.imag)]
            for i, a in enumerate(vec) if abs(a) > 0}


def _normalised(vec: np.ndarray) -> bool:
    return abs(float(np.vdot(vec, vec).real) - 1.0) <= _NORM_TOL


def _translate(result) -> tuple[str, str, str] | None:
    """Map a qclaim Result to (verdict, detail, convention), or None to fall back.

    ``convention`` is "msb_first" / "lsb_first" when the statement is only true under that qubit
    order, and "" when it holds under both, is false, or the order does not matter.
    """
    verdict, msg = result.verdict, result.message
    if verdict == Verdict.VERIFIED:
        return "verified", msg, ""
    if verdict == Verdict.REFUTED:
        return "contradicted", msg, ""
    if verdict == Verdict.CONVENTION_DEPENDENT:
        if result.details.get("holds_msb_first"):
            return ("verified",
                    "matches simulation under the textbook (big-endian) qubit order assumed here, "
                    "but not under Qiskit's little-endian order; the passage does not say which "
                    "it uses", "msb_first")
        return ("unverified",
                "holds only if qubit 0 is the rightmost bit (Qiskit's little-endian order); it "
                "fails under the textbook order, and the passage does not say which it uses",
                "lsb_first")
    return None  # NOT_CHECKABLE / AMBIGUOUS: let the built-in checker decide


def _run(claim_type: str, data: dict, order: str | None) -> tuple[str, str, str] | None:
    raw = {"id": "bridge", "type": claim_type, "data": data}
    if order:
        raw["convention"] = {"qubit_order": order}
    return _translate(_verify(Claim.from_dict(raw)))


# ------------------------------------------------------------------ claim classes

def gate_action(gate: str, vin: np.ndarray, vout: np.ndarray,
                order: str | None = None) -> tuple[str, str, str] | None:
    if not enabled():
        return None
    n = sim.n_qubits_of(vin)
    if n > MAX_QUBITS or vin.size != vout.size:
        return None
    if not (_normalised(vin) and _normalised(vout)):
        return None
    name = sim.canonical_gate_name(gate)
    if n == 1 and name in _QCLAIM_1Q:
        gates = [[name.lower(), 0]]
    elif n == 2 and name in _QCLAIM_2Q:
        gates = [[_QCLAIM_2Q[name], 0, 1]]
    else:
        return None
    return _run("gate_action", {"circuit": {"qubits": n, "gates": gates},
                                "input": _spec(vin), "output": _spec(vout)}, order)


def bell_circuit(vin: np.ndarray, vout: np.ndarray,
                 order: str | None = None) -> tuple[str, str, str] | None:
    if not enabled() or vin.size != 4 or vout.size != 4:
        return None
    if not (_normalised(vin) and _normalised(vout)):
        return None
    return _run("gate_action", {"circuit": {"qubits": 2, "gates": [["h", 0], ["cx", 0, 1]]},
                                "input": _spec(vin), "output": _spec(vout)}, order)


def measurement(vec: np.ndarray, outcome: str, claimed: float,
                order: str | None = None) -> tuple[str, str, str] | None:
    if not enabled():
        return None
    n = sim.n_qubits_of(vec)
    if n > MAX_QUBITS or len(outcome) != n or not _normalised(vec):
        return None
    return _run("born_probability", {"state": _spec(vec), "outcome": outcome,
                                     "probability": float(claimed)}, order)


def entanglement(vec: np.ndarray, claimed_entangled: bool,
                 order: str | None = None) -> tuple[str, str, str] | None:
    if not enabled() or sim.n_qubits_of(vec) != 2:
        return None
    norm = float(np.linalg.norm(vec))
    if norm < 1e-12:
        return None
    # Entanglement is a property of the ray, so prose that omits the 1/sqrt(2) is still checkable.
    return _run("entanglement_status", {"state": _spec(vec / norm),
                                        "entangled": bool(claimed_entangled)}, order)


def normalization(vec: np.ndarray, claimed_normalized: bool,
                  order: str | None = None) -> tuple[str, str, str] | None:
    if not enabled() or sim.n_qubits_of(vec) > MAX_QUBITS:
        return None
    return _run("state_normalization", {"state": _spec(vec), "normalized": bool(claimed_normalized)}, order)
