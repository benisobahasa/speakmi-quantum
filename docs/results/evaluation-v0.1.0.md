# SpeakMi Quantum evaluation report

Corpus: 39 original passages; 31 candidate transformations (20 bad, 3 known-miss, 8 benign); 24 ontology concepts.

These figures describe this small, self-authored corpus only. They are development measurements, not general accuracy claims.

## Pipeline (plain-language view)
- Protected-token preservation: 112/112 = 100.0% (95% CI 97-100%)
- Equation / LaTeX preservation: 9/9 = 100.0% (95% CI 70-100%)
- Plain view status: {'passed': 39, 'warnings': 0, 'flagged': 0}; text changed in 2 of 39 passages
- Flesch Reading Ease (mean): 55.6 -> 55.6
- Mean sentence length (words): 15.24 -> 15.24
- Time per passage: median 3.0 ms, max 80.7 ms

## Ontology concept detection
- Precision 0.976, recall 0.988 (against hand annotation)

## Executable claims
- Annotated claims recognised with the expected verdict: 11/11
- Corpus passages containing a claim that fails simulation: none

## Fidelity engine on candidate transformations
- Bad candidates flagged (warn or fail): 20/20 = 100.0% (95% CI 84-100%)
- ...flagged by at least one *expected* check: 20/20 = 100.0% (95% CI 84-100%)
- ...rejected outright (verdict fail): 19/20 = 95.0% (95% CI 76-99%)
- Benign rewrites rejected (false positives): 0/8 = 0.0% (95% CI 0-32%)
- Benign rewrites with a warning: 0/8 = 0.0% (95% CI 0-32%)
- Known-miss candidates flagged anyway: 0/3
- Checks fired on bad candidates: {'causal_claim_added': 1, 'claim_contradicted': 5, 'conditional_dropped': 2, 'equation_changed': 3, 'misconception_introduced': 5, 'negation_added': 1, 'negation_dropped': 5, 'protected_token_missing': 7, 'quantifier_dropped': 1, 'technical_term_dropped': 4, 'unsupported_addition': 6}
