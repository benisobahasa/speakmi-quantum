"""The small, manually reviewed quantum ontology shipped with the package.

Data lives in ``data/ontology.json`` (CC BY 4.0). The ontology is intentionally tiny: about two
dozen foundational concepts, each with a definition, a plain-language statement, prerequisite and
related concepts, constraints that a transformation must respect, and misconception patterns.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from functools import lru_cache
from importlib import resources
from pathlib import Path

from .tokens import canonical_form

SEVERITIES = {"error", "warning"}


@dataclass(frozen=True)
class Misconception:
    pattern: re.Pattern[str]
    severity: str
    message: str


@dataclass(frozen=True)
class Concept:
    id: str
    name: str
    aliases: tuple[str, ...]
    definition: str
    plain: str
    prerequisites: tuple[str, ...]
    related: tuple[str, ...]
    constraints: tuple[str, ...]
    misconceptions: tuple[Misconception, ...]
    sources: tuple[str, ...]
    keep_terms: tuple[str, ...] = field(default_factory=tuple)

    @property
    def terms(self) -> tuple[str, ...]:
        return (self.name, *self.aliases)


@dataclass(frozen=True)
class ConceptMention:
    concept: Concept
    term: str
    start: int
    end: int


class OntologyError(ValueError):
    pass


class Ontology:
    def __init__(self, data: dict):
        if data.get("schema_version") != 1:
            raise OntologyError("unsupported ontology schema_version")
        self.concepts: dict[str, Concept] = {}
        for raw in data["concepts"]:
            mis = []
            for m in raw.get("misconceptions", []):
                if m["severity"] not in SEVERITIES:
                    raise OntologyError(f"bad severity in {raw['id']}")
                mis.append(Misconception(re.compile(m["pattern"], re.IGNORECASE), m["severity"], m["message"]))
            c = Concept(
                id=raw["id"], name=raw["name"], aliases=tuple(raw.get("aliases", [])),
                definition=raw["definition"], plain=raw["plain"],
                prerequisites=tuple(raw.get("prerequisites", [])),
                related=tuple(raw.get("related", [])),
                constraints=tuple(raw.get("constraints", [])),
                misconceptions=tuple(mis), sources=tuple(raw.get("sources", [])),
                keep_terms=tuple(raw.get("keep_terms", [])),
            )
            if c.id in self.concepts:
                raise OntologyError(f"duplicate concept id {c.id}")
            self.concepts[c.id] = c
        for c in self.concepts.values():
            for ref in (*c.prerequisites, *c.related):
                if ref not in self.concepts:
                    raise OntologyError(f"{c.id} references unknown concept {ref}")
        self._check_acyclic()
        self.symbols = {canonical_form(k): v for k, v in data.get("symbols", {}).items()}
        self._term_index: list[tuple[re.Pattern[str], Concept, str]] = []
        for c in self.concepts.values():
            for term in sorted(set(c.terms), key=len, reverse=True):
                pat = re.compile(r"(?<![\w-])" + re.escape(term).replace(r"\ ", r"\s+") + r"(?![\w])", re.IGNORECASE)
                self._term_index.append((pat, c, term))
        # longest terms first across *all* concepts, so "Hadamard gate" wins over "gate"
        self._term_index.sort(key=lambda x: len(x[2]), reverse=True)

    def _check_acyclic(self) -> None:
        state: dict[str, int] = {}

        def visit(cid: str, path: list[str]) -> None:
            if state.get(cid) == 2:
                return
            if state.get(cid) == 1:
                raise OntologyError("prerequisite cycle: " + " -> ".join([*path, cid]))
            state[cid] = 1
            for p in self.concepts[cid].prerequisites:
                visit(p, [*path, cid])
            state[cid] = 2

        for cid in self.concepts:
            visit(cid, [])

    # -- lookup ---------------------------------------------------------------------------
    def __len__(self) -> int:
        return len(self.concepts)

    def get(self, concept_id: str) -> Concept:
        return self.concepts[concept_id]

    def find_mentions(self, text: str) -> list[ConceptMention]:
        found: list[ConceptMention] = []
        taken: list[tuple[int, int]] = []
        for pat, concept, _term in self._term_index:
            for m in pat.finditer(text):
                if any(s < m.end() and m.start() < e for s, e in taken):
                    continue
                taken.append((m.start(), m.end()))
                found.append(ConceptMention(concept, m.group(0), m.start(), m.end()))
        return sorted(found, key=lambda x: x.start)

    def find_concepts(self, text: str) -> list[Concept]:
        seen: dict[str, Concept] = {}
        for m in self.find_mentions(text):
            seen.setdefault(m.concept.id, m.concept)
        return list(seen.values())

    def symbol_meaning(self, atom_text: str) -> str | None:
        key = canonical_form(atom_text)
        if key in self.symbols:
            return self.symbols[key]
        if re.fullmatch(r"\|[01]+>", key):
            return f"the basis state with bit string {key[1:-1]}"
        if re.fullmatch(r"\|.+>", key):
            return "a ket: a column vector that names a quantum state"
        return None

    def misconception_hits(self, text: str) -> list[tuple[Concept, Misconception, str]]:
        hits = []
        for c in self.concepts.values():
            for mis in c.misconceptions:
                m = mis.pattern.search(text)
                if m:
                    hits.append((c, mis, m.group(0)))
        return hits

    def prerequisite_order(self, ids: list[str]) -> list[str]:
        """Topologically order ``ids`` so prerequisites come first (stable for ties)."""
        wanted = set(ids)
        out: list[str] = []
        visiting: set[str] = set()

        def visit(cid: str) -> None:
            if cid in out or cid in visiting:
                return
            visiting.add(cid)
            for p in self.concepts[cid].prerequisites:
                if p in wanted:
                    visit(p)
            visiting.discard(cid)
            out.append(cid)

        for cid in ids:
            visit(cid)
        return out


@lru_cache(maxsize=1)
def load_default() -> Ontology:
    with resources.files("speakmi_quantum").joinpath("data/ontology.json").open("r", encoding="utf-8") as f:
        return Ontology(json.load(f))


def load_from(path: str | Path) -> Ontology:
    with open(path, encoding="utf-8") as f:
        return Ontology(json.load(f))
