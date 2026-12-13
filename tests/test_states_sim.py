import numpy as np
import pytest

from speakmi_quantum import sim
from speakmi_quantum.states import is_normalized, parse_state


def vec(text):
    return parse_state(text).vector()


@pytest.mark.parametrize("text,expected", [
    ("|0>", [1, 0]),
    ("|+>", [2**-0.5, 2**-0.5]),
    ("(|0> - |1>)/√2", [2**-0.5, -(2**-0.5)]),
    ("(|0> + i|1>)/sqrt(2)", [2**-0.5, 1j * 2**-0.5]),
    ("0.6|0> + 0.8|1>", [0.6, 0.8]),
])
def test_parse_single_qubit(text, expected):
    assert np.allclose(vec(text), expected)


def test_parse_two_qubit_and_product():
    assert np.allclose(vec("1/√2 (|00> + |11>)"), [2**-0.5, 0, 0, 2**-0.5])
    assert np.allclose(vec("|0>|1>"), [0, 1, 0, 0])


@pytest.mark.parametrize("text", ["α|0> + β|1>", "|+>|0>", "|ψ>", "hello", "|0> + |00>"])
def test_unsupported_or_symbolic(text):
    ps = parse_state(text)
    assert ps is None or not ps.is_numeric


def test_normalization():
    assert is_normalized(parse_state("(|0> + |1>)/√2")) is True
    assert is_normalized(parse_state("0.6|0> + 0.9|1>")) is False
    assert is_normalized(parse_state("α|0> + β|1>")) is None


def test_hadamard_and_pauli():
    h0 = sim.Circuit(1).h(0).run("0")
    assert np.allclose(h0, [2**-0.5, 2**-0.5])
    assert np.allclose(sim.Circuit(1).x(0).run("0"), [0, 1])
    assert np.allclose(sim.Circuit(1).z(0).run("1"), [0, -1])
    assert np.allclose(sim.Circuit(1).y(0).run("0"), [0, 1j])
    assert np.allclose(sim.Circuit(1).h(0).h(0).run("1"), [0, 1])


def test_cnot_truth_table():
    for inp, out in [("00", "00"), ("01", "01"), ("10", "11"), ("11", "10")]:
        assert np.allclose(sim.Circuit(2).cx(0, 1).run(inp), sim.basis_state(out))


def test_bell_state_properties():
    bell = sim.bell_pair()
    assert np.allclose(bell, [2**-0.5, 0, 0, 2**-0.5])
    assert sim.is_entangled(bell) and sim.is_maximally_entangled(bell)
    assert not sim.is_entangled(sim.basis_state("01"))
    assert sim.outcome_probability(bell, "00") == pytest.approx(0.5)
    assert sim.outcome_probability(bell, "0") == pytest.approx(0.5)  # marginal on first qubit


def test_big_endian_convention_matches_kets():
    # |10>: qubit 0 is 1. CNOT with control 0 flips target 1.
    assert np.allclose(sim.Circuit(2).cx(0, 1).run("10"), sim.basis_state("11"))
    # control 1, target 0 on |01> flips qubit 0
    assert np.allclose(sim.Circuit(2).cx(1, 0).run("01"), sim.basis_state("11"))


def test_unitarity_preserves_norm():
    rng = np.random.default_rng(0)
    psi = rng.normal(size=8) + 1j * rng.normal(size=8)
    psi /= np.linalg.norm(psi)
    out = sim.Circuit(3).h(0).cx(0, 1).rz(0.3, 2).swap(0, 2).run(psi)
    assert np.linalg.norm(out) == pytest.approx(1.0)


def test_global_phase_equality():
    a = np.array([1, 1]) / 2**0.5
    assert sim.equal_up_to_global_phase(a, 1j * a)
    assert not sim.exactly_equal(a, 1j * a)
    assert not sim.equal_up_to_global_phase(a, np.array([1, -1]) / 2**0.5)


def test_bloch_vector():
    assert sim.bloch_vector(sim.basis_state("0")) == pytest.approx((0, 0, 1))
    assert sim.bloch_vector(sim.Circuit(1).h(0).run("0")) == pytest.approx((1, 0, 0))


def test_circuit_validation():
    with pytest.raises(ValueError):
        sim.Circuit(2).cx(0, 0)
    with pytest.raises(ValueError):
        sim.Circuit(2).h(5)
