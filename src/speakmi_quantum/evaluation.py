"""Reproducible evaluation on the bundled corpus.

Two data sets ship with the package (``data/corpus/``):

``passages.jsonl``   original, openly licensed passages with annotations
``candidates.jsonl`` candidate transformations of those passages: *bad* (contain an injected
                     error the checks should catch), *known_miss* (errors the checks are known
                     not to catch; kept on purpose, see docs/LIMITATIONS.md) and *benign*
                     (harmless rewrites the checks must not reject)

All numbers are reported with the data-set size. They describe this small corpus only and must
not be read as general accuracy claims.
"""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass
from importlib import resources
from pathlib import Path
from statistics import mean
from typing import Any

from . import qclaim_bridge
from .claims import check_claims
from .fidelity import check_transformation
from .ontology import Ontology, load_default
from .pipeline import TransformOptions, transform_text
from .textutil import avg_sentence_length, flesch_reading_ease
from .tokens import canonical_form, check_preservation, extract_protected


def _read_jsonl(path: Path | None, resource: str) -> list[dict[str, Any]]:
    if path is not None:
        text = Path(path).read_text(encoding="utf-8")
    else:
        text = resources.files("speakmi_quantum").joinpath(f"data/corpus/{resource}").read_text(encoding="utf-8")
    return [json.loads(line) for line in text.splitlines() if line.strip()]


def load_corpus(path: Path | None = None) -> list[dict[str, Any]]:
    return _read_jsonl(path, "passages.jsonl")


def load_candidates(path: Path | None = None) -> list[dict[str, Any]]:
    return _read_jsonl(path, "candidates.jsonl")


def wilson_interval(successes: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for a proportion."""
    if n == 0:
        return (0.0, 0.0)
    p = successes / n
    denom = 1 + z**2 / n
    centre = (p + z**2 / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z**2 / (4 * n**2)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


@dataclass
class Rate:
    successes: int
    total: int

    @property
    def value(self) -> float:
        return 1.0 if self.total == 0 else self.successes / self.total

    def to_dict(self) -> dict[str, Any]:
        lo, hi = wilson_interval(self.successes, self.total)
        return {"successes": self.successes, "total": self.total,
                "rate": round(self.value, 4), "ci95": [round(lo, 4), round(hi, 4)]}


def evaluate(onto: Ontology | None = None, corpus: list[dict] | None = None,
             candidates: list[dict] | None = None) -> dict[str, Any]:
    onto = onto or load_default()
    corpus = corpus if corpus is not None else load_corpus()
    candidates = candidates if candidates is not None else load_candidates()
    by_id = {p["id"]: p for p in corpus}

    tok = Rate(0, 0)
    eq = Rate(0, 0)
    flesch_b: list[float] = []
    flesch_a: list[float] = []
    sent_b: list[float] = []
    sent_a: list[float] = []
    plain_status = {"passed": 0, "warnings": 0, "flagged": 0}
    plain_changed = 0
    timings: list[float] = []
    contradicted_in_corpus: list[str] = []
    c_tp = c_fp = c_fn = 0
    claim_ok = claim_total = 0
    claims_unverified_or_missing: list[str] = []

    for p in corpus:
        t0 = time.perf_counter()
        res = transform_text(p["text"], TransformOptions(ontology=onto)).passages[0]
        timings.append(time.perf_counter() - t0)
        plain = res.view("plain")
        assert plain is not None
        pres = check_preservation(p["text"], plain.body)
        tok.total += pres.total
        tok.successes += pres.preserved
        canon_plain = canonical_form(plain.body)
        for t in extract_protected(p["text"]):
            if t.kind in {"equation", "latex"}:
                eq.total += 1
                eq.successes += t.canonical in canon_plain
        plain_status[plain.status] += 1
        plain_changed += plain.body != p["text"]
        flesch_b.append(flesch_reading_ease(p["text"]))
        flesch_a.append(flesch_reading_ease(plain.body))
        sent_b.append(avg_sentence_length(p["text"]))
        sent_a.append(avg_sentence_length(plain.body))

        found = {c.id for c in onto.find_concepts(p["text"])}
        gold = set(p["concepts"])
        c_tp += len(found & gold)
        c_fp += len(found - gold)
        c_fn += len(gold - found)

        results = check_claims(p["text"])
        if any(r.verdict == "contradicted" for r in results):
            contradicted_in_corpus.append(p["id"])
        for exp in p["expected_claims"]:
            claim_total += 1
            if any(r.kind == exp["kind"] and r.verdict == exp["verdict"] for r in results):
                claim_ok += 1
            else:
                claims_unverified_or_missing.append(p["id"])

    # --- fidelity engine against candidate transformations --------------------------------
    bad = Rate(0, 0)            # bad candidates that were flagged (warn or fail)
    bad_expected = Rate(0, 0)   # ...and at least one expected check fired
    bad_blocked = Rate(0, 0)    # ...and the verdict was fail (would be rejected)
    benign_fail = Rate(0, 0)
    benign_warn = Rate(0, 0)
    miss_caught = 0
    miss_total = 0
    check_counts: dict[str, int] = {}
    undetected: list[dict[str, str]] = []
    false_positives: list[dict[str, str]] = []
    for c in candidates:
        orig = by_id[c["passage"]]["text"]
        rep = check_transformation(orig, c["candidate"], ontology=onto)
        fired = rep.checks_fired
        if c["kind"] == "bad":
            bad.total += 1
            bad_expected.total += 1
            bad_blocked.total += 1
            if rep.verdict != "pass":
                bad.successes += 1
            if fired & set(c["expected_checks"]):
                bad_expected.successes += 1
            else:
                undetected.append({"id": c["id"], "note": c["note"], "fired": ",".join(sorted(fired)) or "-"})
            if rep.verdict == "fail":
                bad_blocked.successes += 1
            for name in fired:
                check_counts[name] = check_counts.get(name, 0) + 1
        elif c["kind"] == "known_miss":
            miss_total += 1
            miss_caught += rep.verdict != "pass"
        else:
            benign_fail.total += 1
            benign_warn.total += 1
            if rep.verdict == "fail":
                benign_fail.successes += 1
                false_positives.append({"id": c["id"], "note": c["note"], "fired": ",".join(sorted(fired))})
            if rep.verdict == "warn":
                benign_warn.successes += 1

    precision = c_tp / (c_tp + c_fp) if (c_tp + c_fp) else 1.0
    recall = c_tp / (c_tp + c_fn) if (c_tp + c_fn) else 1.0
    ms = sorted(t * 1000 for t in timings)
    return {
        "dataset": {"passages": len(corpus), "candidates": len(candidates),
                    "bad": bad.total, "known_miss": miss_total, "benign": benign_fail.total,
                    "ontology_concepts": len(onto)},
        "pipeline": {
            "protected_token_preservation": tok.to_dict(),
            "equation_preservation": eq.to_dict(),
            "plain_view_status": plain_status,
            "plain_view_changed_text": plain_changed,
            "flesch_reading_ease_before": round(mean(flesch_b), 1),
            "flesch_reading_ease_after": round(mean(flesch_a), 1),
            "avg_sentence_words_before": round(mean(sent_b), 2),
            "avg_sentence_words_after": round(mean(sent_a), 2),
            "median_ms_per_passage": round(ms[len(ms) // 2], 1),
            "max_ms_per_passage": round(ms[-1], 1),
        },
        "ontology": {"concept_precision": round(precision, 3), "concept_recall": round(recall, 3)},
        "claims": {
            "backend": qclaim_bridge.backend_name(),
            "annotated_claims": claim_total,
            "recognised_with_expected_verdict": claim_ok,
            "corpus_passages_with_contradicted_claim": contradicted_in_corpus,
            "missing_or_wrong": claims_unverified_or_missing,
        },
        "fidelity": {
            "bad_flagged": bad.to_dict(),
            "bad_flagged_by_expected_check": bad_expected.to_dict(),
            "bad_blocked_verdict_fail": bad_blocked.to_dict(),
            "benign_false_positive_fail": benign_fail.to_dict(),
            "benign_warning": benign_warn.to_dict(),
            "known_misses_caught_anyway": {"caught": miss_caught, "total": miss_total},
            "checks_fired_on_bad": dict(sorted(check_counts.items())),
            "undetected_by_expected_check": undetected,
            "false_positives": false_positives,
        },
    }


def format_markdown(r: dict[str, Any]) -> str:
    def pct(d: dict[str, Any]) -> str:
        lo, hi = d["ci95"]
        return f"{d['successes']}/{d['total']} = {d['rate'] * 100:.1f}% (95% CI {lo * 100:.0f}-{hi * 100:.0f}%)"

    d, pl, f, cl = r["dataset"], r["pipeline"], r["fidelity"], r["claims"]
    lines = [
        "# SpeakMi Quantum evaluation report",
        "",
        f"Corpus: {d['passages']} original passages; {d['candidates']} candidate transformations "
        f"({d['bad']} bad, {d['known_miss']} known-miss, {d['benign']} benign); "
        f"{d['ontology_concepts']} ontology concepts.",
        "",
        "These figures describe this small, self-authored corpus only. They are development "
        "measurements, not general accuracy claims.",
        "",
        "## Pipeline (plain-language view)",
        f"- Protected-token preservation: {pct(pl['protected_token_preservation'])}",
        f"- Equation / LaTeX preservation: {pct(pl['equation_preservation'])}",
        f"- Plain view status: {pl['plain_view_status']}; text changed in {pl['plain_view_changed_text']} of {d['passages']} passages",
        f"- Flesch Reading Ease (mean): {pl['flesch_reading_ease_before']} -> {pl['flesch_reading_ease_after']}",
        f"- Mean sentence length (words): {pl['avg_sentence_words_before']} -> {pl['avg_sentence_words_after']}",
        f"- Time per passage: median {pl['median_ms_per_passage']} ms, max {pl['max_ms_per_passage']} ms",
        "",
        "## Ontology concept detection",
        f"- Precision {r['ontology']['concept_precision']}, recall {r['ontology']['concept_recall']} (against hand annotation)",
        "",
        "## Executable claims",
        f"- Claim verification backend: {cl['backend']}",
        f"- Annotated claims recognised with the expected verdict: {cl['recognised_with_expected_verdict']}/{cl['annotated_claims']}",
        f"- Corpus passages containing a claim that fails simulation: {cl['corpus_passages_with_contradicted_claim'] or 'none'}",
        "",
        "## Fidelity engine on candidate transformations",
        f"- Bad candidates flagged (warn or fail): {pct(f['bad_flagged'])}",
        f"- ...flagged by at least one *expected* check: {pct(f['bad_flagged_by_expected_check'])}",
        f"- ...rejected outright (verdict fail): {pct(f['bad_blocked_verdict_fail'])}",
        f"- Benign rewrites rejected (false positives): {pct(f['benign_false_positive_fail'])}",
        f"- Benign rewrites with a warning: {pct(f['benign_warning'])}",
        f"- Known-miss candidates flagged anyway: {f['known_misses_caught_anyway']['caught']}/{f['known_misses_caught_anyway']['total']}",
        f"- Checks fired on bad candidates: {f['checks_fired_on_bad']}",
    ]
    if f["undetected_by_expected_check"]:
        lines += ["", "### Bad candidates where no expected check fired"]
        lines += [f"- {u['id']}: {u['note']} (fired: {u['fired']})" for u in f["undetected_by_expected_check"]]
    if f["false_positives"]:
        lines += ["", "### False positives"]
        lines += [f"- {u['id']}: {u['note']} (fired: {u['fired']})" for u in f["false_positives"]]
    return "\n".join(lines) + "\n"


def main(argv: list[str] | None = None) -> int:
    import argparse

    ap = argparse.ArgumentParser(description="Evaluate SpeakMi Quantum on the bundled corpus")
    ap.add_argument("--json", action="store_true", help="print JSON instead of Markdown")
    ap.add_argument("--out", type=Path, help="write the report to this file")
    args = ap.parse_args(argv)
    report = evaluate()
    text = json.dumps(report, indent=2, ensure_ascii=False) if args.json else format_markdown(report)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
