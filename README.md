# SpeakMi Quantum

Meaning-preserving, neuroinclusive reading support for quantum science text, with **executable fidelity checks**.

Quantum material is hard to read for reasons that are not only mathematical: dense prose, unfamiliar terms, several notations at once. SpeakMi Quantum turns a passage into several *user-selectable views* (plain language, step by step, terminology, mathematical context, concept links) while keeping the original text and all mathematics untouched, and then **checks the result** so that a friendlier explanation cannot silently say something false.

> **Status: v0.1.0, an early prototype.** It covers about two dozen foundational concepts (qubits, superposition, measurement, basic gates, entanglement, a first look at error correction). It is a set of safeguards, not a proof system. Read [docs/LIMITATIONS.md](docs/LIMITATIONS.md) before relying on any output.

## What makes it different

Most text simplifiers only try to be readable. Here every candidate rewrite has to pass layered checks:

| Layer | What it catches | Example |
|---|---|---|
| Protected tokens | equations, kets, Greek symbols, numbers, units, gate and algorithm names changed or lost | `\|ψ> = α\|0> + β\|1>` rewritten as `β\|0> + α\|1>` |
| Unsupported additions | numbers or symbols that appear only in the rewrite | "...takes 3 steps" |
| Equation structure (SymPy) | a changed right-hand side for the same left-hand side | `\|-> = (\|0> + \|1>)/√2` |
| Semantic cues | dropped negations, dropped conditions, dropped "only/always/all", added causal language | "never reveals" becomes "reveals" |
| Ontology rules | known misconception patterns | "amplitudes are just probabilities" |
| **Executable claims** | gate actions, measurement probabilities, entanglement, normalisation checked by **running a simulator** (optionally with the standalone [qclaim](https://github.com/benisobahasa/qclaim) verifier, which is also aware of qubit-order conventions) | "Applying a Hadamard gate to \|0> gives \|1>" is contradicted |

If a check fails, the pipeline shows the original wording instead and says why.

## Quick start

```bash
pip install -e ".[dev]"
python examples/quickstart.py

# transform a file into a self-contained, accessible reading page
speakmi-quantum transform examples/sample.html --format html -o reading.html

# verify a candidate rewrite against its original
speakmi-quantum verify --original-text "Applying a Hadamard gate to |0> gives (|0> + |1>)/√2." \
                       --candidate-text "Applying a Hadamard gate to |0> gives |1>."

# check only the executable statements in a text
speakmi-quantum claims passage.txt

# run the bundled evaluation
speakmi-quantum evaluate
```

Python API:

```python
from speakmi_quantum import transform_text

result = transform_text("Applying a Hadamard gate to |0> gives (|0> + |1>)/√2.")
passage = result.passages[0]
print([(v.kind, v.status) for v in passage.views])
print([(c.kind, c.verdict) for c in passage.claims])   # [('gate_action', 'verified')]
```

You can plug in your own rewriting model (for example a local LLM) through `CallableBackend`; its proposals are always passed through the same checks. See [examples/custom_backend.py](examples/custom_backend.py).

## Verification backend: qclaim (optional)

Statements in prose are found by this package and checked by the built-in simulator. If the standalone [qclaim](https://github.com/benisobahasa/qclaim) library is installed, the statements it supports are checked by it instead:

```bash
pip install -e ".[qclaim]"      # or: pip install "qclaim @ git+https://github.com/benisobahasa/qclaim.git"
python - <<'PY'
from speakmi_quantum.claims import check_claims
print(check_claims("Applying a CNOT gate to |10> gives |10>.")[0])
PY
```

What it changes:

* A multi-qubit statement that is only true under Qiskit's little-endian qubit order is reported as `unverified` (with an explanation), not `contradicted`.
* A rewrite is judged under the qubit-order convention of its source passage.
* Amplitude/probability confusion ("probability 0.707") is named in the verdict.

Select the backend with `SPEAKMI_QUANTUM_CLAIM_BACKEND=auto|qclaim|builtin` (default `auto`: use qclaim if it is importable). Without qclaim everything works as in v0.1.0. On the bundled corpus the evaluation figures below are identical for both backends.

## Browser extension (prototype)

The Firefox extension in [`extension/`](extension) reads the page or your selection, sends it to a server **running on your own computer**, and shows the views in a side panel without modifying the page.

```bash
speakmi-quantum serve            # 127.0.0.1:8765, stores nothing, logs no content
# Firefox: about:debugging -> This Firefox -> Load Temporary Add-on -> extension/manifest.json
```

See [docs/PRIVACY.md](docs/PRIVACY.md). The extension is tested against the panel renderer in jsdom only; it has **not** yet been tested across Firefox versions or on pages with strict content-security policies.

## Measured results on the bundled corpus

39 original passages and 31 candidate rewrites, all written for this project. Full report: [docs/results/evaluation-v0.1.0.md](docs/results/evaluation-v0.1.0.md).

| Measure | Result |
|---|---|
| Protected tokens preserved by the plain-language view | 112 / 112 |
| Equations / LaTeX preserved | 9 / 9 |
| Annotated executable claims recognised with the right verdict | 11 / 11 |
| Bad rewrites flagged by an expected check | 20 / 20 (95% CI 84-100%) |
| Bad rewrites rejected outright | 19 / 20 |
| Harmless rewrites wrongly rejected | 0 / 8 (95% CI 0-32%) |
| Known-miss rewrites (errors the checks cannot see) caught | 0 / 3, kept on purpose |
| Median processing time per passage | about 3 ms |

**Read these numbers carefully.** The corpus is small, written by the same person who designed the checks, so detection rates are optimistic development figures, not accuracy claims. The rule-based plain-language view changes the wording of only 2 of 39 passages and does **not** measurably improve readability on its own; the value today is in the structured views and the checks. Whether the views help real readers is untested and needs the user study described in [docs/user-study/](docs/user-study/protocol.md).

## Repository layout

```
src/speakmi_quantum/   library, CLI, local server
  tokens.py            protected-token extraction and canonical comparison
  sim.py states.py     state-vector simulator and ket/superposition parser
  claims.py            executable claim checks
  fidelity.py          layered fidelity engine
  views.py rewrite.py  view builders, rule-based rewriting, model backend interface
  ontology.py          concept ontology loader (data/ontology.json)
  extract.py           stdlib HTML extraction
  evaluation.py        reproducible evaluation (data/corpus/*.jsonl)
extension/             Firefox WebExtension prototype (+ jsdom tests)
docs/                  architecture, evaluation, ontology, limitations, privacy, user-study kit
tests/                 117 tests with qclaim installed (104 run, 1 module skipped, without)
```

## Development

```bash
make install   # editable install with dev tools
make test      # pytest
make lint      # ruff
cd extension && npm install && npm test
```

## Licensing

* Software: **Apache License 2.0** (see [LICENSE](LICENSE)).
* Ontology and corpus (`src/speakmi_quantum/data/`): **CC BY 4.0**, see [DATA_LICENSE.md](DATA_LICENSE.md). All bundled corpus text is original to this project, so no third-party licences apply.

## Citing

See [CITATION.cff](CITATION.cff).
