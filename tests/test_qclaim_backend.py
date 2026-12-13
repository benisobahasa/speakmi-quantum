"""Integration with the standalone qclaim verifier (skipped when qclaim is not installed)."""

import json
from pathlib import Path

import pytest

pytest.importorskip("qclaim")

from speakmi_quantum import qclaim_bridge as qb  # noqa: E402
from speakmi_quantum.claims import check_claims, infer_qubit_order  # noqa: E402
from speakmi_quantum.fidelity import check_transformation  # noqa: E402

CORPUS = Path(__file__).resolve().parent.parent / "src" / "speakmi_quantum" / "data" / "corpus"


@pytest.fixture()
def backend(monkeypatch):
    def use(name):
        monkeypatch.setenv("SPEAKMI_QUANTUM_CLAIM_BACKEND", name)
    return use


def _texts():
    for fname, field in (("passages.jsonl", "text"), ("candidates.jsonl", "candidate")):
        for line in (CORPUS / fname).read_text(encoding="utf-8").splitlines():
            if line.strip():
                yield json.loads(line)[field]


def test_backend_selection(backend):
    backend("builtin")
    assert qb.backend_name() == "builtin"
    backend("qclaim")
    assert qb.backend_name().startswith("qclaim ")
    backend("nonsense")
    with pytest.raises(ValueError):
        qb.enabled()


def test_builtin_rejects_little_endian(backend):
    backend("builtin")
    with pytest.raises(ValueError):
        check_claims("Applying a CNOT gate to |10> gives |11>.", qubit_order="lsb_first")


def test_parity_with_builtin_under_the_textbook_order(backend):
    """With the built-in checker's own (big-endian) convention fixed, verdicts must be identical."""
    def verdicts(name, text):
        backend(name)
        results = check_claims(text, qubit_order="msb_first")
        return [(r.kind, r.key, r.verdict) for r in results]

    for text in _texts():
        assert verdicts("qclaim", text) == verdicts("builtin", text), text


def test_auto_order_only_differs_where_the_order_matters(backend):
    """Without a fixed order, verdicts may differ from v0.1.0 only for little-endian-only claims."""
    def run(name, text):
        backend(name)
        return {(r.key): (r.verdict, r.convention) for r in check_claims(text)}

    for text in _texts():
        new, old = run("qclaim", text), run("builtin", text)
        assert new.keys() == old.keys(), text
        for key in new:
            if new[key][0] != old[key][0]:
                assert new[key] == ("unverified", "lsb_first") and old[key][0] == "contradicted", (
                    text, new[key], old[key])


def test_big_endian_claim_is_verified_with_a_note(backend):
    backend("qclaim")
    (r,) = check_claims("Applying a CNOT gate to |10> gives |11>.")
    assert r.verdict == "verified" and r.convention == "msb_first"
    assert "little-endian" in r.detail


def test_little_endian_only_claim_is_unverified_not_contradicted(backend):
    backend("qclaim")
    (r,) = check_claims("Applying a CNOT gate to |10> gives |10>.")
    assert r.verdict == "unverified" and r.convention == "lsb_first"
    backend("builtin")
    (old,) = check_claims("Applying a CNOT gate to |10> gives |10>.")
    assert old.verdict == "contradicted"  # the v0.1.0 false alarm this integration removes


def test_explicit_order_decides(backend):
    backend("qclaim")
    text = "Applying a CNOT gate to |10> gives |10>."
    assert check_claims(text, qubit_order="msb_first")[0].verdict == "contradicted"
    assert check_claims(text, qubit_order="lsb_first")[0].verdict == "verified"


def test_amplitude_mistaken_for_probability_is_named(backend):
    backend("qclaim")
    text = "Measuring (|0> + |1>)/√2 in the computational basis gives 0 with probability 0.7071."
    (r,) = check_claims(text)
    assert r.verdict == "contradicted" and "confusion" in r.detail


def test_unnormalised_prose_entanglement_still_checked(backend):
    backend("qclaim")
    (r,) = check_claims("The state |00> + |11> is entangled.")
    assert r.verdict == "verified"


@pytest.mark.parametrize("text", [
    "The state (|00> + |11>)/√2 is maximally entangled.",          # no qclaim class
    "Measuring (|00> + |11>)/√2 gives 0 with probability 1/2.",     # partial-register outcome
])
def test_unsupported_shapes_fall_back_to_builtin(backend, text):
    backend("qclaim")
    results = check_claims(text)
    assert results and results[0].verdict == "verified"
    assert "qclaim" not in results[0].detail


def test_infer_qubit_order():
    assert infer_qubit_order([]) == "msb_first"


def test_rewrite_is_judged_under_the_sources_convention(backend):
    """A Qiskit-order source must not have its faithful rewrite flagged, and a wrong one must be."""
    backend("qclaim")
    source = "Applying a CNOT gate to |10> gives |10>."          # true only if qubit 0 is rightmost
    faithful = "Applying a CNOT gate to |10> gives |10>, so nothing changes."
    wrong = "Applying a CNOT gate to |10> gives |11>."
    assert infer_qubit_order(check_claims(source)) == "lsb_first"
    ok = check_transformation(source, faithful)
    assert not [f for f in ok.findings if f.check == "claim_contradicted"]
    bad = check_transformation(source, wrong)
    assert [f for f in bad.findings if f.check == "claim_contradicted"]
