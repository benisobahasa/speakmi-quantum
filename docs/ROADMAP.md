# Roadmap

v0.1.0 is the engineering baseline. What exists and what is still to do:

## Done in v0.1.0

* Protected-token engine, small simulator, executable claim checks, layered fidelity engine
* 24-concept ontology, six views, rule-based rewriting, optional model backend interface
* CLI, local server, Firefox extension prototype, accessible static reading page
* Evaluation harness with 39 passages and 31 candidate rewrites; 105 Python tests and 4 extension tests

## Next

1. **Independent expert review of the ontology** (blocking for any public claim of correctness). Recruit a quantum educator or researcher; record their changes in the ontology history.
2. **Held-out evaluation.** Grow the corpus towards 60-100 openly licensed passages with source and licence recorded for each; have independent reviewers write error-injected candidates and rate fidelity, so detection rates are not self-assessed.
3. **Circuit-aware views.** Parse Qiskit/Cirq/OpenQASM snippets found in documentation and generate matching Dirac notation, state vector, probability table and plain description from the same circuit.
4. **Cross-checks against an independent simulator** (Qiskit or Cirq, with the endianness reversal documented) to guard against bugs in the built-in simulator. *Partly addressed:* qclaim now handles qubit-order conventions; the independent-simulator cross-check is still planned (in qclaim).
5. **More claim patterns**, driven by what real passages contain: amplitudes, phases, Bloch-sphere positions, simple circuits.
6. **Extension hardening.** Test on supported Firefox versions and strict-CSP pages, keyboard and screen-reader pass, optional Chrome build.
7. **Optional local model backend** with a documented setup, evaluated against the rule-based baseline using the same fidelity gate.
8. **User study** following [user-study/protocol.md](user-study/protocol.md), after ethics guidance is obtained.
9. **Integrations** such as a Sphinx/Jupyter plugin for documentation sites.

## Non-goals for now

Full PDF reconstruction, general physics, diagnosis-based profiles, anything that stores or transmits reading data.
