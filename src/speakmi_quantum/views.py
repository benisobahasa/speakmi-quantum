"""Cognitive representation engine: builds the user-selectable views of a passage.

Views (see ``docs/ARCHITECTURE.md``):

``original``     the unchanged source text (always available)
``plain``        plain-language rewrite (rules, optionally a local model) gated by fidelity checks
``steps``        the passage split into short verbatim pieces
``terminology``  technical terms explained in context, without replacing them
``math``         equations and symbols with meanings, plus values *computed* from the expression
``connections``  prerequisite and related concepts

Every view carries a ``status``: ``passed`` (all automated checks passed), ``warnings``
(non-blocking findings), ``flagged`` (a check failed, original text is shown instead) or
``original``. A view is never presented as verified correct, only as having passed checks.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

import sympy as sp

from .fidelity import check_transformation
from .ontology import Ontology
from .rewrite import RewriteBackend, backend_rewrite, rule_based_rewrite
from .states import parse_state, split_equation
from .textutil import split_sentences
from .tokens import canonical_form, extract_atoms, extract_protected

ALL_VIEWS = ("original", "plain", "steps", "terminology", "math", "connections")


@dataclass
class View:
    kind: str
    title: str
    body: str = ""
    items: list[dict[str, Any]] = field(default_factory=list)
    status: str = "passed"
    generated_by: str = "rules"
    findings: list[dict[str, Any]] = field(default_factory=list)
    note: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def original_view(text: str) -> View:
    return View("original", "Original text", body=text, status="original", generated_by="source")


def plain_view(text: str, onto: Ontology, backend: RewriteBackend | None = None) -> View:
    candidates: list[tuple[str, str]] = []
    if backend is not None:
        proposal = backend_rewrite(text, backend)
        if proposal is not None:
            candidates.append((f"model:{backend.name}", proposal))
    candidates.append(("rules", rule_based_rewrite(text)))

    rejected: list[dict[str, Any]] = []
    chosen: tuple[str, str, Any] | None = None
    for source, cand in candidates:
        rep = check_transformation(text, cand, ontology=onto)
        if rep.verdict != "fail":
            chosen = (source, cand, rep)
            break
        rejected.extend({**f.to_dict(), "candidate": source} for f in rep.errors)

    background = [
        {"concept": c.name, "text": c.plain, "source": "ontology"}
        for c in onto.find_concepts(text)[:4]
    ]
    if chosen is None:
        return View("plain", "Plain-language version", body=text, items=background, status="flagged",
                    generated_by="source", findings=rejected,
                    note="Automated checks rejected every rewrite, so the original wording is shown.")
    source, body, rep = chosen
    status = "warnings" if rep.verdict == "warn" else "passed"
    note = "" if body != text else "No simplification was needed under the baseline rules."
    if source.startswith("model:") and rejected:
        note = "A model proposal was rejected by the checks; this version comes from the rules."
    return View("plain", "Plain-language version", body=body, items=background, status=status,
                generated_by=source, findings=[f.to_dict() for f in rep.findings if f.severity != "info"],
                note=note)


def steps_view(text: str) -> View:
    steps: list[str] = []
    for sent in split_sentences(text):
        parts = [p.strip() for p in re.split(r";\s+", sent) if p.strip()]
        steps.extend(parts)
    items = [{"n": i + 1, "text": s} for i, s in enumerate(steps)]
    return View("steps", "Step by step", items=items, generated_by="rules",
                note="Each step is a verbatim piece of the original passage.")


def terminology_view(text: str, onto: Ontology) -> View:
    items = []
    seen: set[str] = set()
    for m in onto.find_mentions(text):
        if m.concept.id in seen:
            continue
        seen.add(m.concept.id)
        items.append({
            "term": m.term, "concept": m.concept.name, "plain": m.concept.plain,
            "definition": m.concept.definition, "constraints": list(m.concept.constraints),
            "sources": list(m.concept.sources),
        })
    return View("terminology", "Technical terms", items=items, generated_by="ontology",
                note="Terms keep their scientific names; these notes are reviewed ontology entries.")


def _computed_for_equation(rhs: str) -> dict[str, Any] | None:
    ps = parse_state(rhs)
    if ps is None:
        return None
    amps = {k: sp.sstr(v) for k, v in ps.amplitudes.items()}
    out: dict[str, Any] = {"amplitudes": amps}
    if ps.is_numeric:
        probs = {k: round(float(sp.N(sp.Abs(v) ** 2)), 6) for k, v in ps.amplitudes.items()}
        n2 = float(sp.N(ps.norm_squared()))
        out["probabilities"] = probs
        out["normalised"] = abs(n2 - 1) < 1e-9
        out["note"] = "Computed from the expression with the Born rule (computational basis)."
    else:
        terms = " + ".join(f"|{sp.sstr(v)}|^2" for v in ps.amplitudes.values())
        out["note"] = (f"Outcome probabilities are the squared magnitudes of the amplitudes; "
                       f"a valid state needs {terms} = 1.")
    return out


def math_view(text: str, onto: Ontology) -> View:
    items: list[dict[str, Any]] = []
    seen: set[str] = set()
    for tok in extract_protected(text):
        if tok.kind == "equation":
            key = tok.canonical
            if key in seen:
                continue
            seen.add(key)
            item: dict[str, Any] = {"kind": "equation", "expr": tok.text, "meaning": None}
            sides = split_equation(tok.text)
            if sides:
                comp = _computed_for_equation(sides[1])
                if comp:
                    item["computed"] = comp
            items.append(item)
    for tok in extract_atoms(text):
        if tok.kind in {"number", "number_unit"}:
            continue
        key = tok.canonical
        if key in seen:
            continue
        seen.add(key)
        meaning = onto.symbol_meaning(tok.text)
        if meaning:
            items.append({"kind": tok.kind, "expr": tok.text, "meaning": meaning})
    return View("math", "Mathematical context", items=items, generated_by="ontology+computation",
                note="Expressions are shown exactly as in the source; meanings come from the ontology.")


def connections_view(text: str, onto: Ontology) -> View:
    found = onto.find_concepts(text)
    ids = [c.id for c in found]
    order = onto.prerequisite_order(ids)
    items = []
    for cid in order:
        c = onto.get(cid)
        items.append({
            "concept": c.name,
            "in_passage": cid in ids,
            "prerequisites": [onto.get(p).name for p in c.prerequisites],
            "related": [onto.get(r).name for r in c.related],
        })
    return View("connections", "How the ideas connect", items=items, generated_by="ontology",
                note="Concepts are listed prerequisites first.")


def build_views(text: str, onto: Ontology, wanted: tuple[str, ...], backend: RewriteBackend | None) -> list[View]:
    views: list[View] = []
    for kind in ALL_VIEWS:
        if kind not in wanted:
            continue
        if kind == "original":
            views.append(original_view(text))
        elif kind == "plain":
            views.append(plain_view(text, onto, backend))
        elif kind == "steps":
            views.append(steps_view(text))
        elif kind == "terminology":
            v = terminology_view(text, onto)
            if v.items:
                views.append(v)
        elif kind == "math":
            v = math_view(text, onto)
            if v.items:
                views.append(v)
        elif kind == "connections":
            v = connections_view(text, onto)
            if len(v.items) > 1:
                views.append(v)
    return views


__all__ = ["ALL_VIEWS", "View", "build_views", "canonical_form"]
