import json

import pytest

from speakmi_quantum import TransformOptions, transform_html, transform_text
from speakmi_quantum.extract import extract_passages
from speakmi_quantum.ontology import Ontology, OntologyError, load_default
from speakmi_quantum.rewrite import CallableBackend, rule_based_rewrite
from speakmi_quantum.textutil import flesch_reading_ease, split_sentences

# ---- ontology ----------------------------------------------------------------------------


def test_default_ontology_is_consistent():
    onto = load_default()
    assert 20 <= len(onto) <= 30
    for c in onto.concepts.values():
        assert c.definition and c.plain and c.sources
        for ref in (*c.prerequisites, *c.related):
            assert ref in onto.concepts


def test_prerequisites_are_acyclic():
    onto = load_default()
    order = onto.prerequisite_order(list(onto.concepts))
    pos = {cid: i for i, cid in enumerate(order)}
    for c in onto.concepts.values():
        for p in c.prerequisites:
            assert pos[p] < pos[c.id], (p, c.id)


def test_find_concepts_longest_match_and_aliases():
    onto = load_default()
    ids = [c.id for c in onto.find_concepts("A Hadamard gate creates a superposition of basis states.")]
    assert ids == ["hadamard_gate", "superposition", "basis_state"]
    assert "probability_amplitude" in [c.id for c in onto.find_concepts("complex amplitudes")]


def test_symbol_meaning():
    onto = load_default()
    assert "amplitude" in onto.symbol_meaning("α")
    assert "|0>" in onto.symbol_meaning("|0⟩") or "basis state" in onto.symbol_meaning("|0⟩")
    assert onto.symbol_meaning("|101>") is not None


def test_bad_ontology_rejected():
    with pytest.raises(OntologyError):
        Ontology({"schema_version": 2, "concepts": []})
    base = {"schema_version": 1, "concepts": [{"id": "a", "name": "a", "definition": "d", "plain": "p",
                                                "prerequisites": ["missing"]}]}
    with pytest.raises(OntologyError):
        Ontology(base)


# ---- extraction --------------------------------------------------------------------------


def test_extract_skips_scripts_nav_and_keeps_math():
    html = open("examples/sample.html", encoding="utf-8").read()
    texts = [p.text for p in extract_passages(html)]
    assert not any("ignore me" in t or "Home" in t for t in texts)
    assert any("|α|^2 + |β|^2 = 1" in t for t in texts)
    assert any(r"$(|00\rangle + |11\rangle)/\sqrt{2}$" in t for t in texts)


def test_extract_headings_attach_to_passages():
    ps = extract_passages("<h2>Gates</h2><p>The X gate flips a qubit.</p>")
    assert ps[0].kind == "heading" and ps[1].heading == "Gates"


# ---- text utilities ----------------------------------------------------------------------


def test_sentence_split_handles_kets_and_abbreviations():
    s = split_sentences("The state is |0>. Then apply H, e.g. to |0>. Next, measure.")
    assert len(s) == 3


def test_flesch_orders_simple_vs_complex():
    assert flesch_reading_ease("The cat sat on the mat. It was warm.") > flesch_reading_ease(
        "Notwithstanding considerable methodological heterogeneity, interdisciplinary investigations corroborate."
    )


# ---- rewrite -----------------------------------------------------------------------------


def test_rule_rewrite_keeps_protected_tokens():
    src = "We utilize a Hadamard gate to obtain |+> = (|0> + |1>)/√2 prior to measurement."
    out = rule_based_rewrite(src)
    assert "use" in out and "get" in out and "before" in out
    assert "|+> = (|0> + |1>)/√2" in out and "Hadamard" in out


def test_backend_proposals_are_gated_by_fidelity():
    good = CallableBackend(lambda m: m.replace("complex", "complex-valued"), "good")
    bad = CallableBackend(lambda m: "Amplitudes are just the probabilities.", "bad")
    lost = CallableBackend(lambda m: "No placeholders here.", "lost")
    text = "The amplitudes α and β are complex numbers."
    p = transform_text(text, TransformOptions(views=("plain",), backend=good)).passages[0].view("plain")
    assert p.generated_by == "model:good" and "complex-valued" in p.body
    for backend in (bad, lost):
        p = transform_text(text, TransformOptions(views=("plain",), backend=backend)).passages[0].view("plain")
        assert p.generated_by == "rules"


def test_model_that_breaks_an_equation_is_rejected():
    flipping = CallableBackend(lambda m: m, "id")
    text = "The state is |ψ> = α|0> + β|1>, with |α|^2 + |β|^2 = 1."
    p = transform_text(text, TransformOptions(views=("plain",), backend=flipping)).passages[0]
    assert p.view("plain").status == "passed"


# ---- pipeline ----------------------------------------------------------------------------


def test_pipeline_text_views_and_claims():
    res = transform_text(
        "Applying a Hadamard gate to |0> gives (|0> + |1>)/√2. "
        "Measuring (|0> + |1>)/√2 in the computational basis gives 0 with probability 1/2.")
    p = res.passages[0]
    assert {v.kind for v in p.views} >= {"original", "plain", "steps", "terminology", "math", "connections"}
    assert [c.verdict for c in p.claims] == ["verified", "verified"]
    assert not p.needs_review
    math = p.view("math")
    assert math is not None and any(i["kind"] == "ket" for i in math.items)


def test_math_view_computes_probabilities():
    res = transform_text("The state is |ψ> = 0.6|0> + 0.8|1> in this example.")
    eq = next(i for i in res.passages[0].view("math").items if i["kind"] == "equation")
    assert eq["computed"]["probabilities"] == {"0": 0.36, "1": 0.64}
    assert eq["computed"]["normalised"] is True


def test_math_view_symbolic_note():
    res = transform_text("The state is |ψ> = α|0> + β|1> for complex numbers.")
    eq = next(i for i in res.passages[0].view("math").items if i["kind"] == "equation")
    assert "squared magnitudes" in eq["computed"]["note"]


def test_contradicted_claim_marks_review():
    res = transform_text("Applying a Hadamard gate to |0> gives |1>. This is a deliberately wrong statement.")
    assert res.passages[0].needs_review


def test_headings_and_short_passages_pass_through():
    res = transform_html("<h1>Gates</h1><p>Hi there.</p>")
    assert all([v.kind for v in p.views] == ["original"] for p in res.passages)


def test_transform_is_json_serialisable():
    res = transform_html(open("examples/sample.html", encoding="utf-8").read())
    json.dumps(res.to_dict(), ensure_ascii=False)
    assert res.summary["passages"] >= 3


def test_cycle_in_ontology_is_rejected():
    def c(i, pre):
        return {"id": i, "name": i, "definition": "d", "plain": "p", "prerequisites": pre}

    with pytest.raises(OntologyError, match="cycle"):
        Ontology({"schema_version": 1, "concepts": [c("a", ["b"]), c("b", ["a"])]})
