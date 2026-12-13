# Ontology

`src/speakmi_quantum/data/ontology.json`, licensed CC BY 4.0.

## Schema (version 1)

```jsonc
{
  "schema_version": 1,
  "concepts": [{
    "id": "superposition",            // unique slug
    "name": "superposition",
    "aliases": ["superpositions"],    // surface forms searched in text
    "definition": "...",              // precise, for the terminology view
    "plain": "...",                   // plain-language statement, reviewed by hand
    "prerequisites": ["qubit"],       // acyclic; used to order concept links
    "related": ["interference"],
    "constraints": ["..."],           // statements a rewrite must not violate
    "misconceptions": [{ "pattern": "regex", "severity": "error|warning", "message": "..." }],
    "sources": ["Nielsen & Chuang (2010), Ch. 1.2"]
  }],
  "symbols": { "α": "the complex amplitude of |0>" }
}
```

## Adding or changing a concept

1. State the definition and the plain statement. Both must be defensible to an expert; hedge rather than simplify into error.
2. List constraints as things a rewrite must not do.
3. Add a misconception pattern only if it targets a *specific wrong claim*. Prefer patterns that cannot match correct negated sentences (for example "does not allow ..."). Add a test with a correct sentence that must not match.
4. Cite an authoritative source.
5. Run `pytest`. The loader rejects unknown references and prerequisite cycles.

## Review status

The v0.1.0 entries were written by the project lead, who is a computational linguist and **not** a quantum physicist. They have not yet been reviewed by an independent quantum expert. That review is an explicit milestone; until it happens, treat the ontology as a draft.
