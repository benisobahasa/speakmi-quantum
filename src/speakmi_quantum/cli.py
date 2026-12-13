"""Command-line interface: ``speakmi-quantum``."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import __version__
from .claims import check_claims
from .fidelity import check_transformation
from .ontology import load_default
from .pipeline import TransformOptions, transform_html, transform_text
from .render import to_html, to_markdown
from .views import ALL_VIEWS


def _read(arg: str | None) -> str:
    if arg is None or arg == "-":
        return sys.stdin.read()
    return Path(arg).read_text(encoding="utf-8")


def _cmd_transform(a: argparse.Namespace) -> int:
    views = tuple(v.strip() for v in a.views.split(",") if v.strip())
    bad = [v for v in views if v not in ALL_VIEWS]
    if bad:
        print(f"unknown view(s): {bad}; choose from {list(ALL_VIEWS)}", file=sys.stderr)
        return 2
    opts = TransformOptions(views=views)
    src = _read(a.input)
    res = transform_html(src, opts) if (a.html or (a.input and a.input.endswith((".html", ".htm")))) else transform_text(src, opts)
    out = {"json": lambda: json.dumps(res.to_dict(), ensure_ascii=False, indent=2),
           "md": lambda: to_markdown(res), "html": lambda: to_html(res)}[a.format]()
    if a.output:
        Path(a.output).write_text(out, encoding="utf-8")
        print(f"wrote {a.output}", file=sys.stderr)
    else:
        print(out)
    return 0


def _cmd_verify(a: argparse.Namespace) -> int:
    orig = a.original_text if a.original_text is not None else Path(a.original).read_text(encoding="utf-8")
    cand = a.candidate_text if a.candidate_text is not None else Path(a.candidate).read_text(encoding="utf-8")
    rep = check_transformation(orig, cand)
    if a.json:
        print(json.dumps(rep.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"verdict: {rep.verdict}  (protected tokens preserved: {rep.protected_preserved}/{rep.protected_total})")
        for f in rep.findings:
            print(f"  [{f.severity}] {f.check}: {f.message}" + (f"  <{f.evidence}>" if f.evidence else ""))
    return 0 if rep.verdict != "fail" else 1


def _cmd_claims(a: argparse.Namespace) -> int:
    results = check_claims(_read(a.input))
    if a.json:
        print(json.dumps([r.to_dict() for r in results], ensure_ascii=False, indent=2))
    else:
        for r in results:
            print(f"[{r.verdict}] {r.kind}: {r.text}\n    {r.detail}")
        if not results:
            print("no checkable statements found (this is not evidence of correctness)")
    return 1 if any(r.verdict == "contradicted" for r in results) else 0


def _cmd_ontology(a: argparse.Namespace) -> int:
    onto = load_default()
    if a.json:
        print(json.dumps([{"id": c.id, "name": c.name, "aliases": list(c.aliases), "prerequisites": list(c.prerequisites)}
                          for c in onto.concepts.values()], indent=2))
    else:
        for c in onto.concepts.values():
            print(f"{c.id:26s} {c.name}  (needs: {', '.join(c.prerequisites) or '-'})")
    return 0


def _cmd_serve(a: argparse.Namespace) -> int:
    from .server import serve

    serve(a.host, a.port, a.token, a.allow_remote)
    return 0


def _cmd_evaluate(a: argparse.Namespace) -> int:
    from .evaluation import main as eval_main

    return eval_main((["--json"] if a.json else []) + (["--out", a.out] if a.out else []))


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="speakmi-quantum", description=__doc__)
    p.add_argument("--version", action="version", version=__version__)
    sub = p.add_subparsers(dest="cmd", required=True)

    t = sub.add_parser("transform", help="build views for a text or HTML file")
    t.add_argument("input", nargs="?", help="file path, or '-' for stdin")
    t.add_argument("--html", action="store_true", help="treat input as HTML")
    t.add_argument("--views", default=",".join(ALL_VIEWS))
    t.add_argument("--format", choices=["json", "md", "html"], default="md")
    t.add_argument("-o", "--output")
    t.set_defaults(fn=_cmd_transform)

    v = sub.add_parser("verify", help="check a candidate rewrite against its original")
    v.add_argument("original", nargs="?")
    v.add_argument("candidate", nargs="?")
    v.add_argument("--original-text")
    v.add_argument("--candidate-text")
    v.add_argument("--json", action="store_true")
    v.set_defaults(fn=_cmd_verify)

    c = sub.add_parser("claims", help="verify executable statements by simulation")
    c.add_argument("input", nargs="?")
    c.add_argument("--json", action="store_true")
    c.set_defaults(fn=_cmd_claims)

    o = sub.add_parser("ontology", help="list the bundled concepts")
    o.add_argument("--json", action="store_true")
    o.set_defaults(fn=_cmd_ontology)

    s = sub.add_parser("serve", help="run the local API used by the browser extension")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8765)
    s.add_argument("--token")
    s.add_argument("--allow-remote", action="store_true")
    s.set_defaults(fn=_cmd_serve)

    e = sub.add_parser("evaluate", help="run the bundled evaluation")
    e.add_argument("--json", action="store_true")
    e.add_argument("--out")
    e.set_defaults(fn=_cmd_evaluate)

    a = p.parse_args(argv)
    if a.cmd == "verify" and not ((a.original or a.original_text is not None) and (a.candidate or a.candidate_text is not None)):
        p.error("verify needs ORIGINAL and CANDIDATE (files) or --original-text/--candidate-text")
    return a.fn(a)


if __name__ == "__main__":
    raise SystemExit(main())
