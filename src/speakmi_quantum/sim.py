"""A tiny, dependency-light state-vector simulator used for *executable* verification.

Convention: **big-endian**. Qubit 0 is the leftmost symbol of a ket, so ``|01>`` means qubit 0 is
``0`` and qubit 1 is ``1``; basis index = int("01", 2). This matches how kets are written in most
textbooks (Nielsen & Chuang) and in the passages this project processes. Qiskit uses the opposite
(little-endian) convention for bit strings, so cross-checking against Qiskit requires reversing
the bit order.
"""

from __future__ import annotations

import numpy as np

SQ2 = 1 / np.sqrt(2)

SINGLE_QUBIT_GATES: dict[str, np.ndarray] = {
    "I": np.eye(2, dtype=complex),
    "X": np.array([[0, 1], [1, 0]], dtype=complex),
    "Y": np.array([[0, -1j], [1j, 0]], dtype=complex),
    "Z": np.array([[1, 0], [0, -1]], dtype=complex),
    "H": np.array([[1, 1], [1, -1]], dtype=complex) * SQ2,
    "S": np.array([[1, 0], [0, 1j]], dtype=complex),
    "T": np.array([[1, 0], [0, np.exp(1j * np.pi / 4)]], dtype=complex),
}
GATE_ALIASES = {
    "HADAMARD": "H", "NOT": "X", "PAULI-X": "X", "PAULI-Y": "Y", "PAULI-Z": "Z",
    "PAULI X": "X", "PAULI Y": "Y", "PAULI Z": "Z",
}


def canonical_gate_name(name: str) -> str:
    key = name.strip().upper()
    return GATE_ALIASES.get(key, key)


def basis_state(bits: str) -> np.ndarray:
    n = len(bits)
    v = np.zeros(2**n, dtype=complex)
    v[int(bits, 2)] = 1.0
    return v


def rotation(axis: str, theta: float) -> np.ndarray:
    c, s = np.cos(theta / 2), np.sin(theta / 2)
    if axis == "x":
        return np.array([[c, -1j * s], [-1j * s, c]], dtype=complex)
    if axis == "y":
        return np.array([[c, -s], [s, c]], dtype=complex)
    if axis == "z":
        return np.array([[np.exp(-1j * theta / 2), 0], [0, np.exp(1j * theta / 2)]], dtype=complex)
    raise ValueError(f"unknown rotation axis {axis!r}")


class Circuit:
    """Minimal circuit builder. All methods return ``self`` so calls can be chained."""

    def __init__(self, n_qubits: int):
        if n_qubits < 1 or n_qubits > 16:
            raise ValueError("n_qubits must be between 1 and 16")
        self.n = n_qubits
        self.ops: list[tuple] = []

    # single-qubit
    def gate(self, name: str, q: int, matrix: np.ndarray | None = None) -> Circuit:
        self._check(q)
        self.ops.append(("1q", name, q, matrix))
        return self

    def h(self, q: int) -> Circuit: return self.gate("H", q)
    def x(self, q: int) -> Circuit: return self.gate("X", q)
    def y(self, q: int) -> Circuit: return self.gate("Y", q)
    def z(self, q: int) -> Circuit: return self.gate("Z", q)
    def s(self, q: int) -> Circuit: return self.gate("S", q)
    def t(self, q: int) -> Circuit: return self.gate("T", q)
    def rx(self, theta: float, q: int) -> Circuit: return self.gate("RX", q, rotation("x", theta))
    def ry(self, theta: float, q: int) -> Circuit: return self.gate("RY", q, rotation("y", theta))
    def rz(self, theta: float, q: int) -> Circuit: return self.gate("RZ", q, rotation("z", theta))

    # two-qubit
    def cx(self, control: int, target: int) -> Circuit:
        self._check(control, target)
        self.ops.append(("cu", "X", control, target))
        return self

    def cz(self, control: int, target: int) -> Circuit:
        self._check(control, target)
        self.ops.append(("cu", "Z", control, target))
        return self

    def swap(self, a: int, b: int) -> Circuit:
        self._check(a, b)
        self.ops.append(("swap", a, b))
        return self

    def _check(self, *qs: int) -> None:
        for q in qs:
            if not 0 <= q < self.n:
                raise ValueError(f"qubit index {q} out of range for {self.n} qubits")
        if len(set(qs)) != len(qs):
            raise ValueError("qubit indices must be distinct")

    # execution
    def run(self, initial: np.ndarray | str | None = None) -> np.ndarray:
        if initial is None:
            state = basis_state("0" * self.n)
        elif isinstance(initial, str):
            state = basis_state(initial)
        else:
            state = np.asarray(initial, dtype=complex)
        if state.shape != (2**self.n,):
            raise ValueError("initial state has the wrong dimension")
        psi = state.reshape((2,) * self.n)
        for op in self.ops:
            if op[0] == "1q":
                _, name, q, mat = op
                u = mat if mat is not None else SINGLE_QUBIT_GATES[name]
                psi = _apply_1q(psi, u, q)
            elif op[0] == "cu":
                _, name, c, t = op
                psi = _apply_controlled(psi, SINGLE_QUBIT_GATES[name], c, t)
            elif op[0] == "swap":
                psi = np.swapaxes(psi, op[1], op[2])
        return psi.reshape(-1)


def _apply_1q(psi: np.ndarray, u: np.ndarray, q: int) -> np.ndarray:
    out = np.tensordot(u, psi, axes=([1], [q]))
    return np.moveaxis(out, 0, q)


def _apply_controlled(psi: np.ndarray, u: np.ndarray, control: int, target: int) -> np.ndarray:
    psi = psi.copy()
    idx = [slice(None)] * psi.ndim
    idx[control] = 1
    sub = psi[tuple(idx)]
    t_axis = target if target < control else target - 1
    psi[tuple(idx)] = np.moveaxis(np.tensordot(u, sub, axes=([1], [t_axis])), 0, t_axis)
    return psi


# ---------------------------------------------------------------------------------------------
# State utilities
# ---------------------------------------------------------------------------------------------


def n_qubits_of(state: np.ndarray) -> int:
    n = int(round(np.log2(state.size)))
    if 2**n != state.size:
        raise ValueError("state dimension is not a power of two")
    return n


def norm(state: np.ndarray) -> float:
    return float(np.linalg.norm(state))


def probabilities(state: np.ndarray) -> np.ndarray:
    return np.abs(state) ** 2


def outcome_probability(state: np.ndarray, outcome: str) -> float:
    """Probability of measuring ``outcome`` on the first ``len(outcome)`` qubits (computational basis)."""
    n = n_qubits_of(state)
    k = len(outcome)
    if k > n:
        raise ValueError("outcome has more bits than the state has qubits")
    probs = probabilities(state).reshape((2**k, 2 ** (n - k)))
    return float(probs[int(outcome, 2)].sum())


def equal_up_to_global_phase(a: np.ndarray, b: np.ndarray, tol: float = 1e-9) -> bool:
    if a.shape != b.shape:
        return False
    na, nb = norm(a), norm(b)
    if na < tol or nb < tol:
        return False
    return abs(abs(np.vdot(a / na, b / nb)) - 1.0) < tol


def exactly_equal(a: np.ndarray, b: np.ndarray, tol: float = 1e-9) -> bool:
    return a.shape == b.shape and bool(np.allclose(a, b, atol=tol))


def schmidt_coefficients(state: np.ndarray, subsystem_qubits: int = 1) -> np.ndarray:
    """Schmidt coefficients for the cut between the first ``subsystem_qubits`` qubits and the rest."""
    n = n_qubits_of(state)
    if not 1 <= subsystem_qubits < n:
        raise ValueError("need at least one qubit on each side of the cut")
    m = (state / norm(state)).reshape((2**subsystem_qubits, 2 ** (n - subsystem_qubits)))
    return np.linalg.svd(m, compute_uv=False)


def is_entangled(state: np.ndarray, subsystem_qubits: int = 1, tol: float = 1e-9) -> bool:
    """True if the pure state is entangled across the given bipartition (Schmidt rank > 1)."""
    s = schmidt_coefficients(state, subsystem_qubits)
    return int(np.sum(s > tol)) > 1


def is_maximally_entangled(state: np.ndarray, subsystem_qubits: int = 1, tol: float = 1e-9) -> bool:
    s = schmidt_coefficients(state, subsystem_qubits)
    k = min(2**subsystem_qubits, state.size // 2**subsystem_qubits)
    return len(s) == k and bool(np.allclose(s, 1 / np.sqrt(k), atol=tol))


def bloch_vector(state: np.ndarray) -> tuple[float, float, float]:
    if state.shape != (2,):
        raise ValueError("Bloch vector is defined for a single qubit")
    s = state / norm(state)
    x = 2 * np.real(np.conj(s[0]) * s[1])
    y = 2 * np.imag(np.conj(s[0]) * s[1])
    z = abs(s[0]) ** 2 - abs(s[1]) ** 2
    return float(x), float(y), float(z)


def bell_pair() -> np.ndarray:
    return Circuit(2).h(0).cx(0, 1).run("00")
