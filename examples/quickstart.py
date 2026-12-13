"""Quickstart: transform a passage, inspect the views, and verify a candidate rewrite."""

from speakmi_quantum import transform_text
from speakmi_quantum.fidelity import check_transformation

passage = (
    "Applying a Hadamard gate to |0> gives (|0> + |1>)/√2. "
    "Measuring (|0> + |1>)/√2 in the computational basis gives 0 with probability 1/2."
)

result = transform_text(passage)
p = result.passages[0]
print("views:", [(v.kind, v.status) for v in p.views])
print("claims:", [(c.kind, c.verdict) for c in p.claims])
print("needs review:", p.needs_review)

# A rewrite that sounds fine but is physically wrong is caught by simulation:
bad = "Applying a Hadamard gate to |0> gives |1>. Measuring (|0> + |1>)/√2 gives 0 with probability 1/2."
report = check_transformation(passage, bad)
print("\nverdict for the bad rewrite:", report.verdict)
for f in report.findings:
    print(f"  [{f.severity}] {f.check}: {f.message}")
