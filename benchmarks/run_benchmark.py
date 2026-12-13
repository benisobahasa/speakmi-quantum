"""Run the bundled evaluation and write a Markdown + JSON report to benchmarks/results/."""

import json
from pathlib import Path

from speakmi_quantum.evaluation import evaluate, format_markdown

out = Path(__file__).parent / "results"
out.mkdir(exist_ok=True)
report = evaluate()
(out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
(out / "report.md").write_text(format_markdown(report), encoding="utf-8")
print(format_markdown(report))
