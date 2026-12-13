import pytest

from speakmi_quantum.tokens import (
    canonical_form,
    check_preservation,
    extract_atoms,
    extract_protected,
    mask,
    unmask,
)


def kinds(text):
    return [(t.kind, t.text) for t in extract_protected(text)]


def test_equation_with_kets_and_greek():
    toks = kinds("The state is |ψ> = α|0> + β|1>, where α and β are complex.")
    assert ("equation", "|ψ> = α|0> + β|1>") in toks
    assert ("greek", "α") in toks


def test_parenthesised_superposition_equation():
    toks = kinds("Applying H gives |+> = (|0> + |1>)/√2 in the end.")
    assert ("equation", "|+> = (|0> + |1>)/√2") in toks


def test_abs_square_is_one_token():
    toks = kinds("The probabilities are |α|^2 and |β|^2.")
    assert ("expression", "|α|^2") in toks and ("expression", "|β|^2") in toks
    assert not any(k == "number" for k, _ in toks)


def test_plain_english_equals_is_not_an_equation():
    assert not any(k == "equation" for k, _ in kinds("This is a = b and nothing else."))


def test_numbers_units_gates_algorithms():
    toks = kinds("Grover's algorithm on a CNOT gate took 100 ms at 15 mK with 50% success.")
    got = {k for k, _ in toks}
    assert {"algorithm", "gate", "number_unit"} <= got


def test_latex_is_a_single_token():
    toks = kinds(r"A state $|\psi\rangle = \alpha|0\rangle$ is shown.")
    assert [k for k, _ in toks] == ["latex"]


def test_canonical_ignores_notation_variants():
    assert canonical_form("|0⟩") == canonical_form("|0>") == canonical_form(r"|0\rangle")
    assert canonical_form(r"\alpha|0\rangle") == canonical_form("α|0>")
    assert canonical_form("1/√2") == canonical_form("1/sqrt2")


def test_mask_roundtrip_and_placeholders():
    text = "The state |ψ> = α|0> + β|1> has 3 parts and uses a CNOT gate."
    masked, toks = mask(text)
    assert "⟦0⟧" in masked and "|ψ>" not in masked
    assert unmask(masked, toks) == text


def test_preservation_accepts_typographic_changes_but_not_content_changes():
    a = "The state is |ψ> = α|0> + β|1>."
    assert check_preservation(a, "The state is |ψ⟩ = α|0⟩ + β|1⟩.").rate == 1.0
    bad = check_preservation(a, "The state is |ψ> = β|0> + α|1>.")
    assert bad.rate < 1.0


def test_added_atoms_reported():
    r = check_preservation("A qubit has 2 states.", "A qubit has 3 states.")
    assert any(t.text == "3" for t in r.added)
    assert any(t.text == "2" for t in r.missing)


def test_atoms_inside_equations():
    atoms = [t.text for t in extract_atoms("|ψ> = α|0> + β|1>")]
    assert "α" in atoms and "|0>" in atoms


@pytest.mark.parametrize("text", ["", "no math here at all", "Just words, and a comma."])
def test_no_tokens(text):
    assert extract_protected(text) == []
