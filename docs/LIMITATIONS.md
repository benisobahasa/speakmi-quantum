# Limitations

This project is a set of **safeguards**. It does not prove that any text is scientifically correct. Known limits of v0.1.0:

## What the checks cannot see

* **Semantic reversals that keep the same tokens.** "polynomial time" becoming "exponential time", "loss" becoming "gain", or "before" becoming "after" are not detected. Three such cases are kept in the corpus as `known_miss` on purpose, and a test fails if that changes silently.
* **Anything outside the recognised claim patterns.** The claim checker understands a handful of sentence shapes about gates, measurement probabilities, entanglement and normalisation. A statement that matches no pattern produces *no result*; that is not evidence it is correct.
* **Subtle physics.** Mixed states, density matrices, noise models, continuous-variable systems, and most algorithm-level claims are out of scope.
* **Negation and conditionals are counted, not parsed.** Moving a negation to a different clause can go unnoticed.

## What the tools can get wrong

* **False alarms and misses in token detection.** Equation detection is rule-based. Unusual notation, nonstandard delimiters, or prose that looks like an equation can be mis-segmented.
* **Misconception patterns are narrow regexes.** They flag specific wrong phrasings, not wrong ideas.
* **Term retention warnings are lexical.** A correct paraphrase that avoids a technical term triggers a warning.
* **The ontology is a draft.** Two dozen concepts, written by a non-physicist, not yet expert-reviewed. See [ONTOLOGY.md](ONTOLOGY.md).
* **Simulator conventions.** The built-in simulator is big-endian (qubit 0 is the leftmost bit of a ket). With the optional qclaim backend, statements that are only true under Qiskit's little-endian order are reported as `unverified` instead of `contradicted`, and rewrites are judged under their source's convention. Without qclaim, sources that use another convention can still produce false `contradicted` verdicts for multi-qubit statements. A statement that is true under the textbook order is still reported as `verified` (with a note when it would be false under the other order); the engine cannot know which convention a passage intends unless another statement reveals it.
* **Two verification paths.** Statements outside qclaim's scope use the older built-in checker. Both are small and written by the same author; neither has been cross-checked against an independent simulator such as Qiskit or Cirq yet.
* **Only up to 16 qubits** and only pure states.

## Scope

* English only. HTML and plain text only; PDFs are not reconstructed.
* The rule-based plain-language rewrite is deliberately conservative. On the bundled corpus it changed 2 of 39 passages and did not improve readability scores. Richer rewriting needs an optional model backend, which this release does not ship.
* The Firefox extension is a prototype. It has not been tested across Firefox versions, on pages with strict content-security policies, or with screen readers; the panel's styling can be affected by aggressive page CSS.

## Evidence

* **No human evidence yet.** There is no data showing the views help any group of readers. The study protocol in `docs/user-study/` has not been run.
* **Optimistic metrics.** Checks and test candidates were written by the same person; see [EVALUATION.md](EVALUATION.md).
* The project makes **no clinical or therapeutic claims** and does not assume that any diagnosis implies a particular reading preference.

## Responsible use

Do not present transformed text as a substitute for the original or as peer-reviewed. Keep the original visible, keep the status badges, and report problems through the issue tracker.
