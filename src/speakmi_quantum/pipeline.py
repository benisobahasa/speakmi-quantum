"""End-to-end pipeline: text or HTML in, structured and checked views out."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from .claims import ClaimResult, check_claims, summarize
from .extract import Passage, extract_passages
from .ontology import Ontology, load_default
from .rewrite import RewriteBackend
from .textutil import count_words, flesch_reading_ease
from .views import ALL_VIEWS, View, build_views


@dataclass
class TransformOptions:
    views: tuple[str, ...] = ALL_VIEWS
    backend: RewriteBackend | None = None
    ontology: Ontology | None = None
    min_words: int = 4  # shorter passages (e.g. short headings) are passed through unchanged


@dataclass
class PassageResult:
    id: str
    kind: str
    heading: str | None
    original: str
    views: list[View]
    concepts: list[str]
    claims: list[ClaimResult]
    readability: dict[str, float]
    needs_review: bool

    def view(self, kind: str) -> View | None:
        return next((v for v in self.views if v.kind == kind), None)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id, "kind": self.kind, "heading": self.heading, "original": self.original,
            "views": [v.to_dict() for v in self.views], "concepts": self.concepts,
            "claims": [c.to_dict() for c in self.claims], "readability": self.readability,
            "needs_review": self.needs_review,
        }


@dataclass
class TransformResult:
    passages: list[PassageResult] = field(default_factory=list)
    version: str = "0.1.0"

    @property
    def summary(self) -> dict[str, Any]:
        claims: list[ClaimResult] = [c for p in self.passages for c in p.claims]
        return {
            "passages": len(self.passages),
            "needs_review": sum(p.needs_review for p in self.passages),
            "claims": summarize(claims),
        }

    def to_dict(self) -> dict[str, Any]:
        return {"version": self.version, "summary": self.summary,
                "passages": [p.to_dict() for p in self.passages]}


def _process(p: Passage, opts: TransformOptions, onto: Ontology) -> PassageResult:
    text = p.text
    if p.kind == "heading" or count_words(text) < opts.min_words:
        views = build_views(text, onto, ("original",), None)
        return PassageResult(p.id, p.kind, p.heading, text, views, [], [], {}, False)
    views = build_views(text, onto, opts.views, opts.backend)
    claims = check_claims(text)
    plain = next((v for v in views if v.kind == "plain"), None)
    before = flesch_reading_ease(text)
    after = flesch_reading_ease(plain.body) if plain and plain.body else before
    review = any(v.status == "flagged" for v in views) or any(c.verdict == "contradicted" for c in claims)
    return PassageResult(
        p.id, p.kind, p.heading, text, views, [c.id for c in onto.find_concepts(text)], claims,
        {"flesch_before": round(before, 1), "flesch_after": round(after, 1)}, review,
    )


def transform_text(text: str, options: TransformOptions | None = None) -> TransformResult:
    """Transform plain text. Blank lines separate passages."""
    opts = options or TransformOptions()
    onto = opts.ontology or load_default()
    parts = [x.strip() for x in re.split(r"\n\s*\n", text) if x.strip()]
    passages = [Passage(f"p{i + 1}", "paragraph", re.sub(r"\s+", " ", t), None, "p", i + 1)
                for i, t in enumerate(parts)]
    return TransformResult([_process(p, opts, onto) for p in passages])


def transform_html(html: str, options: TransformOptions | None = None) -> TransformResult:
    """Extract passages from HTML and transform each one."""
    opts = options or TransformOptions()
    onto = opts.ontology or load_default()
    return TransformResult([_process(p, opts, onto) for p in extract_passages(html)])
