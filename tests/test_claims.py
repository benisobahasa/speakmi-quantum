import pytest

from speakmi_quantum.claims import check_claims


def verdicts(text):
    return [(r.kind, r.verdict) for r in check_claims(text)]


@pytest.mark.parametrize("text,expected", [
    ("Applying a Hadamard gate to |0> gives (|0> + |1>)/√2.", ("gate_action", "verified")),
    ("Applying the X gate to |0> yields |1>.", ("gate_action", "verified")),
    ("Applying a Hadamard gate to |0> gives |1>.", ("gate_action", "contradicted")),
    ("Applying a CNOT gate to |10> gives |11>.", ("gate_action", "verified")),
    ("Measuring (|0> + |1>)/√2 in the computational basis gives 0 with probability 1/2.", ("measurement_probability", "verified")),
    ("Measuring (|0> + |1>)/√2 in the computational basis gives 0 with probability 1.", ("measurement_probability", "contradicted")),
    ("For the state 0.6|0> + 0.8|1>, the probability of measuring 1 is 64%.", ("measurement_probability", "verified")),
    ("For the state 0.6|0> + 0.8|1>, the probability of measuring 1 is 36%.", ("measurement_probability", "contradicted")),
    ("The state (|00> + |11>)/√2 is entangled.", ("entanglement", "verified")),
    ("The state (|00> + |11>)/√2 is not entangled.", ("entanglement", "contradicted")),
    ("The state |0>|1> is a product state.", ("entanglement", "verified")),
    ("The state (|00> + |11>)/√2 is maximally entangled.", ("entanglement", "verified")),
    ("The state 0.6|0> + 0.9|1> is normalized.", ("normalization", "contradicted")),
    ("The state (|0> + |1>)/√2 is normalized.", ("normalization", "verified")),
    ("Applying a Hadamard gate to the first qubit of |00> and then a CNOT gate produces (|00> + |11>)/√2.", ("gate_action", "verified")),
])
def test_claim_verdicts(text, expected):
    assert expected in verdicts(text)


def test_global_phase_is_accepted_with_note():
    r = check_claims("Applying a Z gate to |+> yields |->.")
    assert r and r[0].verdict == "verified"


def test_phase_matters_for_relative_phase():
    assert ("gate_action", "contradicted") in verdicts("Applying a Z gate to |+> yields |+>.")


def test_symbolic_states_are_unverified_not_verified():
    r = check_claims("Applying a Hadamard gate to |ψ> gives α|0> + β|1>.")
    assert all(x.verdict != "verified" for x in r)


def test_unrelated_text_produces_no_results():
    assert check_claims("Quantum computing is an exciting field of research.") == []


def test_multiple_sentences():
    text = ("Applying the X gate to |0> yields |1>. Applying the X gate to |1> yields |1>.")
    assert [v for _, v in verdicts(text)] == ["verified", "contradicted"]
