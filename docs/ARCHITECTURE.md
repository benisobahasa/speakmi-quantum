# Architecture

```
HTML / text ──► extract ──► passages
                              │
        ┌─────────────────────┼───────────────────────────────┐
        ▼                     ▼                               ▼
   ontology lookup      view builders                  claim checker
   (concepts, symbols)  original · plain · steps ·     (simulator-backed)
                        terminology · math · links
                              │
                  candidate rewrites ──► fidelity engine ──► pass / warn / fail
                  (rules, optional model)        │
                                                 ▼
                           status per view; failed rewrite ⇒ original shown
                                                 │
                       JSON ─► Markdown / HTML / local server ─► extension panel
```

## Components

**Extraction (`extract.py`)** parses HTML with the standard library. Headings, paragraphs and list items become passages. `<math>` elements yield their TeX annotation (as `$...$`) or `alttext`; `<sub>`/`<sup>` become `_`/`^`. Scripts, styles, navigation and code blocks are skipped. PDF reconstruction is out of scope for v0.1.

**Protected tokens (`tokens.py`)** finds equations, LaTeX, kets, bras, inner products, `|α|^2`-style expressions, gate and algorithm names, numbers with units, and Greek letters. Comparison uses a *canonical form* so `|0⟩`, `|0>` and `\ket{0}` are equal, while `α|0> + β|1>` and `β|0> + α|1>` are not. Masking (`⟦n⟧` placeholders) lets any rewriter work on prose without touching mathematics.

**Simulator and parser (`sim.py`, `states.py`)** implement a small big-endian state-vector simulator (H, X, Y, Z, S, T, rotations, CNOT, CZ, SWAP) and a conservative parser for superpositions such as `(|00> + |11>)/√2` using SymPy. Unsupported notation yields `None`, never a guess.

**Claims (`claims.py`)** recognises a few statement patterns (gate action, measurement probability, entanglement, normalisation) and verifies them by simulation. Verdicts: `verified`, `contradicted`, `unverified`. Text that matches no pattern produces no result, and silence is *not* evidence of correctness.

**Verification backend (`qclaim_bridge.py`).** Finding a statement in prose stays in `claims.py`; *checking* it is delegated to the standalone [qclaim](https://github.com/benisobahasa/qclaim) library when it is installed. Each matched statement is converted to a qclaim claim (gate action, Born probability, entanglement status, normalisation) and the verdict is translated back (`VERIFIED`→`verified`, `REFUTED`→`contradicted`, order-dependent→`verified` or `unverified` with an explanation). Statements qclaim does not cover (more than 4 qubits, unnormalised states, partial-register outcomes, "maximally entangled", entanglement of more than 2 qubits) use the built-in checker exactly as in v0.1.0, and so does everything when qclaim is not installed.

**Qubit order.** Multi-qubit statements can be true under one convention and false under the other. `check_claims(text)` tries both and labels order-dependent statements; `check_claims(text, qubit_order=...)` fixes one. The fidelity engine reads the convention off the *source* passage (`infer_qubit_order`, default big-endian) and judges the rewrite under it.

**Fidelity engine (`fidelity.py`)** runs the layered checks described in the README and returns findings with severity `error`, `warning` or `info`. Verdict: `fail` if any error, `warn` if any warning, else `pass`. `pass` means "no check fired".

**Views (`views.py`)** builds six views. The plain-language view tries a model backend (optional), then the rule-based rewriter, and accepts the first candidate that does not `fail`; if none qualifies, the original text is shown with the reasons. Steps are verbatim pieces of the original. Terminology and connection views come from reviewed ontology entries. The math view adds values *computed* from the expression (amplitudes, Born-rule probabilities, normalisation).

**Ontology (`ontology.py`, `data/ontology.json`)** holds about two dozen concepts with definitions, plain-language statements, prerequisites, constraints, misconception patterns and sources, plus a symbol table. Loading validates references and rejects prerequisite cycles.

**Server and extension** the local server (`server.py`) exposes `GET /health`, `POST /v1/transform`, `POST /v1/verify` on the loopback interface. The extension's background script is the only component that talks to it; the content script renders results with `textContent` only.

## Design decisions

* **Accessibility by choice, not by diagnosis.** Views are toggles. Nothing assumes a diagnosis or that one format suits every neurodivergent reader.
* **Original text is never removed.** Every view sits beside the source.
* **Fail toward the source.** When unsure, show the original and say why.
* **Determinism first.** The baseline needs no model, no network and no GPU. A model is an optional, gated add-on.
* **Honest verdicts.** `unverified` is a first-class result.
