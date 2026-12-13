from speakmi_quantum.fidelity import check_transformation

ORIG = ("A qubit state is |ψ> = α|0> + β|1>, where α and β are complex amplitudes. "
        "The probabilities are |α|^2 and |β|^2, and a measurement never reveals both.")


def checks(candidate, original=ORIG):
    rep = check_transformation(original, candidate)
    return rep.verdict, {f.check for f in rep.findings if f.severity != "info"}


def test_identity_passes():
    assert checks(ORIG) == ("pass", set())


def test_harmless_synonym_passes():
    assert checks(ORIG.replace("reveals", "shows"))[0] == "pass"


def test_dropped_equation_fails():
    v, c = checks("A qubit is described by two complex numbers.")
    assert v == "fail" and "protected_token_missing" in c


def test_swapped_amplitudes_flagged_as_equation_change():
    v, c = checks(ORIG.replace("α|0> + β|1>", "β|0> + α|1>"))
    assert v == "fail" and "equation_changed" in c


def test_negation_dropped():
    v, c = checks(ORIG.replace("never reveals", "reveals"))
    assert v == "fail" and "negation_dropped" in c


def test_new_number_is_unsupported_addition():
    v, c = checks(ORIG + " It takes 3 steps.")
    assert v == "fail" and "unsupported_addition" in c


def test_misconception_detected():
    v, c = checks("Amplitudes are just the probabilities.", "Amplitudes are complex numbers.")
    assert v == "fail" and "misconception_introduced" in c


def test_misconception_already_in_source_is_not_blamed_on_rewrite():
    src = "Superposition is just classical uncertainty."
    rep = check_transformation(src, src)
    assert rep.verdict == "pass"
    assert any(f.check == "misconception_in_source" for f in rep.findings)


def test_conditional_dropped():
    src = "The CNOT gate flips the target qubit if and only if the control qubit is |1>."
    v, c = checks("The CNOT gate flips the target qubit. The control qubit is |1>.", src)
    assert v == "fail" and "conditional_dropped" in c


def test_claim_contradiction_detected():
    src = "Applying a Hadamard gate to |0> gives (|0> + |1>)/√2."
    v, c = checks("Applying a Hadamard gate to |0> gives |1>.", src)
    assert v == "fail" and "claim_contradicted" in c


def test_source_claim_error_is_warned_not_blamed_on_rewrite():
    src = "Applying a Hadamard gate to |0> gives |1>."
    rep = check_transformation(src, src)
    assert rep.verdict == "warn"
    assert any(f.check == "source_claim_contradicted" for f in rep.findings)


def test_unnormalised_source_state_warned():
    src = "The state is |ψ> = 0.6|0> + 0.9|1>."
    rep = check_transformation(src, src)
    assert any(f.check == "source_state_not_normalised" for f in rep.findings)


def test_technical_term_replacement_warns():
    src = "The amplitude of |0> is 1."
    rep = check_transformation(src, "The probability of |0> is 1.")
    assert any(f.check == "technical_term_dropped" for f in rep.findings)


def test_known_limitation_semantic_reversal_is_not_detected():
    """Documented in docs/LIMITATIONS.md: the checks cannot see polynomial -> exponential."""
    src = "Shor's algorithm runs in polynomial time on an ideal quantum computer."
    cand = "Shor's algorithm runs in exponential time on an ideal quantum computer."
    assert check_transformation(src, cand).verdict == "pass"
