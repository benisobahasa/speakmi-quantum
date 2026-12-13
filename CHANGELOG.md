# Changelog

## Unreleased

* **qclaim backend** (optional): executable claims the standalone [qclaim](https://github.com/benisobahasa/qclaim) library supports are now verified by it (up to 4 qubits, normalised states); everything else falls back to the built-in checker, unchanged. Select with `SPEAKMI_QUANTUM_CLAIM_BACKEND` (`auto`, `qclaim`, `builtin`).
* **Qubit-order awareness.** Multi-qubit statements that are only true under Qiskit's little-endian order are now reported as `unverified` with an explanation instead of `contradicted`. `ClaimResult` has a new `convention` field; `check_claims` has a new `qubit_order` argument.
* The fidelity engine judges a rewrite under the qubit-order convention of its *source* passage (`infer_qubit_order`), so a faithful rewrite of a Qiskit-order source is not flagged and a changed result still is.
* Amplitude-versus-probability confusion in measurement statements is named in the verdict detail.
* The evaluation report records which claim backend produced it. On the bundled corpus the figures are identical for both backends.
* 13 new tests (`tests/test_qclaim_backend.py`, skipped when qclaim is not installed).

## 0.1.0 (initial prototype)

* Protected-token extraction with canonical comparison and masking
* State-vector simulator (big-endian), SymPy-backed ket/superposition parser
* Executable claim checks: gate action, measurement probability, entanglement, normalisation
* Layered fidelity engine (tokens, additions, equation structure, semantic cues, ontology rules, claims)
* 24-concept ontology (draft, not yet expert-reviewed) with symbol table
* Views: original, plain language, step by step, terminology, mathematical context (with computed values), concept links
* Rule-based rewriting plus gated optional model backend interface
* CLI, local server, static accessible reading page, Firefox extension prototype
* Evaluation harness: 39 passages, 31 candidate rewrites, regression gates
* 105 Python tests, 4 extension tests
