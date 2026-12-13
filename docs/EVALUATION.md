# Evaluation methodology

Run: `speakmi-quantum evaluate` (or `python benchmarks/run_benchmark.py`). A snapshot of the v0.1.0 run is in [results/evaluation-v0.1.0.md](results/evaluation-v0.1.0.md).

## Data

`src/speakmi_quantum/data/corpus/`

* `passages.jsonl`: 39 original passages with hand-annotated ontology concepts and expected executable claims.
* `candidates.jsonl`: 31 candidate rewrites of those passages, each with a kind:
  * `bad`: contains an injected error that at least one check should catch, with the expected check names
  * `known_miss`: an error the checks are **known** not to catch (kept to avoid overstating results)
  * `benign`: a harmless rewrite that must not be rejected

## Metrics

| Metric | Definition |
|---|---|
| Protected-token preservation | share of top-level protected tokens (canonical form) present in the plain-language view |
| Equation preservation | same, restricted to equations and LaTeX |
| Claim recognition | annotated claims found with the annotated verdict |
| Bad-candidate detection | candidates with verdict `warn`/`fail`; stricter: an *expected* check fired; strictest: verdict `fail` |
| False-positive rate | benign candidates with verdict `fail` (and, separately, with `warn`) |
| Concept precision/recall | detected vs annotated concepts |
| Readability | Flesch Reading Ease (heuristic syllable counter) and mean sentence length |
| Speed | milliseconds per passage |

Proportions are reported with 95% Wilson intervals and the denominator.

## Threats to validity (read before quoting any number)

1. **Same author for checks and test cases.** Candidates were written alongside the checks, so detection is optimistic. A held-out set written by independent reviewers is planned (see ROADMAP).
2. **Small n.** Intervals are wide; "0/8 false positives" is compatible with a true rate up to about 32%.
3. **Synthetic errors.** Injected errors are cleaner than real-world simplification mistakes.
4. **No readability or comprehension evidence.** Flesch scores say little about quantum text; comprehension needs human participants.
5. **English only.**

## Regression gates

`tests/test_cli_server_eval.py` fails if protected-token preservation drops below 100% on the corpus, if a clean passage's plain view is flagged, if annotated claims are no longer recognised, if detection falls below 90%, if any benign rewrite is rejected, or if a known miss starts being caught (which should prompt updating the limitations document).
