"""Scientific fidelity engine.

Given an original passage and a candidate transformation, run layered, explainable checks and
return a report. The checks are *safeguards*, not proofs: a ``pass`` means no check fired, never
that the text is verified correct. See ``docs/LIMITATIONS.md``.

Layers
------
1. protected tokens   equations, kets, numbers, Greek letters, gate/algorithm names preserved
2. unsupported adds   numbers/symbols that appear only in the transformed text
3. equation structure same left-hand side must keep an equivalent right-hand side (SymPy)
4. semantic cues      negations, conditionals, strict quantifiers, causal language
5. ontology rules     known misconception patterns, technical term retention
6. executable claims  gate/measurement/entanglement/normalisation statements checked by simulation
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field

from .claims import ClaimResult, check_claims, infer_qubit_order
from .mathcheck import equation_changes, numeric_state_normalization
from .ontology import Ontology, load_default
from .tokens import check_preservation, extract_protected

ERROR, WARNING, INFO = "error", "warning", "info"


@dataclass
class Finding:
    severity: str
    check: str
    message: str
    evidence: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class FidelityReport:
    findings: list[Finding] = field(default_factory=list)
    claims: list[ClaimResult] = field(default_factory=list)
    protected_total: int = 0
    protected_preserved: int = 0

    @property
    def verdict(self) -> str:
        if any(f.severity == ERROR for f in self.findings):
            return "fail"
        if any(f.severity == WARNING for f in self.findings):
            return "warn"
        return "pass"

    @property
    def errors(self) -> list[Finding]:
        return [f for f in self.findings if f.severity == ERROR]

    @property
    def checks_fired(self) -> set[str]:
        return {f.check for f in self.findings if f.severity in {ERROR, WARNING}}

    def to_dict(self) -> dict:
        return {
            "verdict": self.verdict,
            "findings": [f.to_dict() for f in self.findings],
            "claims": [c.to_dict() for c in self.claims],
            "protected_total": self.protected_total,
            "protected_preserved": self.protected_preserved,
        }


# ---------------------------------------------------------------------------------------------
# Cue lists
# ---------------------------------------------------------------------------------------------

_NEG = re.compile(
    r"\b(?:not|no|never|cannot|can\s?not|neither|nor|none|nothing|without|impossible|unable|"
    r"forbids?|forbidden|prohibits?|"
    r"isn't|aren't|doesn't|don't|won't|can't|couldn't|wouldn't|shouldn't|isn’t|aren’t|doesn’t|don’t|won’t|can’t)\b",
    re.IGNORECASE,
)
_COND = re.compile(
    r"\b(?:if|unless|only\s+if|provided\s+that|assuming|given\s+that|whenever|when|whether|"
    r"as\s+long\s+as|in\s+case|depending\s+on|depends\s+on)\b",
    re.IGNORECASE,
)
_QUANT = re.compile(
    r"\b(?:only|always|never|all|every|each|exactly|at\s+least|at\s+most|both|neither|"
    r"any|must|cannot|necessarily|exclusively|solely)\b",
    re.IGNORECASE,
)
_CAUSE = re.compile(
    r"\b(?:causes?|caused\s+by|because|due\s+to|leads?\s+to|results?\s+in|as\s+a\s+result|"
    r"therefore|consequently|responsible\s+for)\b",
    re.IGNORECASE,
)


def _count(rx: re.Pattern[str], text: str) -> int:
    return len(rx.findall(text))


def _strip_protected(text: str) -> str:
    """Remove protected tokens so words inside equations (e.g. 'i', 'x') are not counted as cues."""
    out, pos = [], 0
    for t in extract_protected(text):
        out.append(text[pos : t.start])
        out.append(" ")
        pos = t.end
    out.append(text[pos:])
    return "".join(out)


# ---------------------------------------------------------------------------------------------
# Main entry point
# ---------------------------------------------------------------------------------------------


def check_transformation(
    original: str,
    transformed: str,
    *,
    ontology: Ontology | None = None,
    check_term_retention: bool = True,
) -> FidelityReport:
    onto = ontology or load_default()
    rep = FidelityReport()
    add = rep.findings.append

    # 1. protected tokens -----------------------------------------------------------------
    pres = check_preservation(original, transformed)
    rep.protected_total, rep.protected_preserved = pres.total, pres.preserved
    for tok in pres.missing:
        add(Finding(ERROR, "protected_token_missing",
                    f"{tok.kind} not preserved in the transformed text", tok.text))

    # 2. unsupported additions --------------------------------------------------------------
    for tok in pres.added:
        if tok.kind in {"number", "number_unit", "ket", "greek", "inner", "bra"}:
            add(Finding(ERROR, "unsupported_addition",
                        f"{tok.kind} appears only in the transformed text", tok.text))
        else:
            add(Finding(WARNING, "unsupported_addition",
                        f"{tok.kind} name appears only in the transformed text", tok.text))

    # 3. equation structure -------------------------------------------------------------------
    orig_eqs = [t for t in extract_protected(original) if t.kind == "equation"]
    trans_eqs = [t for t in extract_protected(transformed) if t.kind == "equation"]
    for eq in orig_eqs:
        for problem in equation_changes(eq, trans_eqs):
            add(Finding(ERROR, "equation_changed", "equation changed in the transformed text", problem))
    for eq in orig_eqs:
        parts = eq.text.split("=", 1)
        if len(parts) == 2:
            res = numeric_state_normalization(parts[1])
            if res is not None and not res[0]:
                add(Finding(WARNING, "source_state_not_normalised",
                            f"state in the source is not normalised (sum of squared amplitudes = {res[1]:.4g})",
                            eq.text))

    # 4. semantic cues ------------------------------------------------------------------------
    o_txt, t_txt = _strip_protected(original), _strip_protected(transformed)
    n_o, n_t = _count(_NEG, o_txt), _count(_NEG, t_txt)
    if n_t < n_o:
        add(Finding(ERROR, "negation_dropped",
                    f"original has {n_o} negation cue(s), transformed text has {n_t}"))
    elif n_t > n_o:
        add(Finding(WARNING, "negation_added",
                    f"transformed text has {n_t - n_o} more negation cue(s) than the original"))
    c_o, c_t = _count(_COND, o_txt), _count(_COND, t_txt)
    if c_t < c_o:
        add(Finding(ERROR, "conditional_dropped",
                    f"original has {c_o} conditional cue(s), transformed text has {c_t}"))
    q_o, q_t = _count(_QUANT, o_txt), _count(_QUANT, t_txt)
    if q_t < q_o:
        add(Finding(WARNING, "quantifier_dropped",
                    f"original has {q_o} limiting word(s) (only/always/all/...), transformed text has {q_t}"))
    k_o, k_t = _count(_CAUSE, o_txt), _count(_CAUSE, t_txt)
    if k_t > k_o:
        add(Finding(WARNING, "causal_claim_added",
                    "transformed text uses more causal language than the original"))

    # 5. ontology rules ----------------------------------------------------------------------
    orig_hits = {(c.id, m.message) for c, m, _ in onto.misconception_hits(original)}
    for concept, mis, snippet in onto.misconception_hits(transformed):
        if (concept.id, mis.message) in orig_hits:
            continue
        add(Finding(ERROR if mis.severity == "error" else WARNING, "misconception_introduced",
                    f"[{concept.name}] {mis.message}", snippet))
    for concept, mis, snippet in onto.misconception_hits(original):
        add(Finding(INFO, "misconception_in_source",
                    f"[{concept.name}] the source passage matches a known misconception pattern: {mis.message}",
                    snippet))
    if check_term_retention:
        t_low = transformed.lower()
        for concept in onto.find_concepts(original):
            surface = [m.term.lower() for m in onto.find_mentions(original) if m.concept.id == concept.id]
            if surface and not any(s in t_low for s in surface):
                add(Finding(WARNING, "technical_term_dropped",
                            f"technical term '{surface[0]}' was replaced or removed", surface[0]))

    # 6. executable claims -------------------------------------------------------------------
    orig_claims = check_claims(original)
    # A rewrite must be judged under the qubit-order convention of its *source*, not guessed anew.
    trans_claims = check_claims(transformed, qubit_order=infer_qubit_order(orig_claims))
    rep.claims = trans_claims or orig_claims
    for c in orig_claims:
        if c.verdict == "contradicted":
            add(Finding(WARNING, "source_claim_contradicted",
                        "a statement in the source fails simulation", f"{c.text} ({c.detail})"))
    orig_bad = {c.key for c in orig_claims if c.verdict == "contradicted"}
    for c in trans_claims:
        if c.verdict == "contradicted" and c.key not in orig_bad:
            add(Finding(ERROR, "claim_contradicted",
                        "a statement in the transformed text fails simulation", f"{c.text} ({c.detail})"))
    t_keys = {c.key for c in trans_claims}
    for c in orig_claims:
        if c.verdict == "verified" and c.key not in t_keys:
            add(Finding(INFO, "claim_not_retained",
                        "a verified statement of the source is not present in the transformed text", c.text))
    return rep
