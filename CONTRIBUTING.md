# Contributing

Thank you for helping make quantum material easier to approach without making it less true.

## Ground rules

1. **Meaning before readability.** A change that makes text friendlier but weakens a check, or hides the original, will not be merged.
2. **Every new check needs tests**, including a correct sentence that must *not* trigger it.
3. **Be honest in verdicts.** Prefer `unverified` over guessing.
4. **No telemetry, no network calls** in the library or server.

## Setup

```bash
pip install -e ".[dev]"
pytest && ruff check src tests benchmarks examples
cd extension && npm install && npm test
```

## Good first contributions

* New executable claim patterns (with simulator-backed verification and tests for both verdicts)
* Ontology concepts or corrections, with a source (see [docs/ONTOLOGY.md](docs/ONTOLOGY.md)); expert review is especially welcome
* Corpus passages: openly licensed or written by you; record source and licence in each entry
* Independently written *bad* and *benign* candidate rewrites for the held-out evaluation
* Accessibility feedback on the reading page and extension panel

## Pull requests

Describe what changed and why; show test output; if the evaluation numbers move, include the new report (`python benchmarks/run_benchmark.py`) and explain the change. Contributions are accepted under Apache-2.0 (code) and CC BY 4.0 (data).

By participating you agree to the [Code of Conduct](CODE_OF_CONDUCT.md).
