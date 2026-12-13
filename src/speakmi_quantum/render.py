"""Static renderers: Markdown and a self-contained, accessible HTML reading page."""

from __future__ import annotations

import html
from typing import Any

from .pipeline import PassageResult, TransformResult

_STATUS_LABEL = {
    "passed": "Passed automated checks",
    "warnings": "Passed with warnings",
    "flagged": "Flagged: original shown",
    "original": "Source text",
}


def _view_to_md(v: dict[str, Any]) -> list[str]:
    out = [f"#### {v['title']} ({_STATUS_LABEL.get(v['status'], v['status'])})", ""]
    if v["body"]:
        out += [v["body"], ""]
    for it in v["items"]:
        if v["kind"] == "steps":
            out.append(f"{it['n']}. {it['text']}")
        elif v["kind"] == "terminology":
            out.append(f"- **{it['term']}**: {it['plain']}")
        elif v["kind"] == "math":
            line = f"- `{it['expr']}`"
            if it.get("meaning"):
                line += f": {it['meaning']}"
            if it.get("computed"):
                c = it["computed"]
                if "probabilities" in c:
                    line += " Computed outcome probabilities: " + ", ".join(
                        f"P({k}) = {p:g}" for k, p in c["probabilities"].items())
                else:
                    line += " " + c.get("note", "")
            out.append(line)
        elif v["kind"] == "connections":
            pre = ", ".join(it["prerequisites"]) or "none"
            out.append(f"- **{it['concept']}** (needs: {pre})")
        else:
            out.append(f"- **{it.get('concept', '')}**: {it.get('text', '')}")
    if v["note"]:
        out += ["", f"_{v['note']}_"]
    return out + [""]


def to_markdown(result: TransformResult) -> str:
    lines = ["# SpeakMi Quantum reading", ""]
    for p in result.passages:
        d = p.to_dict()
        lines.append(f"### Passage {d['id']}" + (f" ({d['heading']})" if d["heading"] else ""))
        lines.append("")
        for v in d["views"]:
            lines += _view_to_md(v)
        for c in d["claims"]:
            lines.append(f"- Claim check ({c['kind']}): **{c['verdict']}**. {c['detail']}")
        lines.append("")
    return "\n".join(lines)


_CSS = """
:root{--bg:#f3f5f7;--surface:#fff;--ink:#14213d;--muted:#4a5568;--line:#d3d9e0;--accent:#17606a;
--ok:#17606a;--warn:#8a4b00;--bad:#a12d2d;--fs:1.125rem;--lh:1.7;--measure:68ch}
@media (prefers-color-scheme:dark){:root{--bg:#10151c;--surface:#18202a;--ink:#e8edf3;--muted:#a9b4c2;
--line:#2c3744;--accent:#6fc3cc;--ok:#6fc3cc;--warn:#e0a458;--bad:#f08a8a}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:"Atkinson Hyperlegible",Lexend,system-ui,sans-serif;
font-size:var(--fs);line-height:var(--lh)}
main{max-width:calc(var(--measure) + 4rem);margin:0 auto;padding:1.5rem 1rem 4rem}
h1{font-size:1.6rem;margin:.2rem 0 1rem}
.controls{display:flex;flex-wrap:wrap;gap:1rem;align-items:center;background:var(--surface);
border:1px solid var(--line);border-radius:6px;padding:.75rem 1rem;margin-bottom:1.5rem;font-size:.95rem}
.controls label{display:flex;gap:.5rem;align-items:center}
article{background:var(--surface);border:1px solid var(--line);border-radius:6px;padding:1rem 1.25rem;margin:0 0 1.25rem}
.orig{max-width:var(--measure);margin:0 0 .5rem}
.math,code{font-family:ui-monospace,"Cascadia Code",Menlo,monospace;font-size:.92em}
details{border-top:1px solid var(--line);padding:.4rem 0}
summary{cursor:pointer;font-weight:600;padding:.35rem 0}
summary:focus-visible,input:focus-visible,button:focus-visible{outline:3px solid var(--accent);outline-offset:2px}
.badge{font-size:.8rem;font-weight:600;border:1px solid currentColor;border-radius:999px;padding:0 .55rem;margin-left:.5rem}
.passed{color:var(--ok)}.warnings{color:var(--warn)}.flagged{color:var(--bad)}.original{color:var(--muted)}
.note{color:var(--muted);font-size:.9rem}
ul,ol{max-width:var(--measure);padding-left:1.4rem}
@media (prefers-reduced-motion:reduce){*{transition:none!important;animation:none!important}}
"""

_JS = """
const r=document.documentElement.style;
document.getElementById('fs').oninput=e=>r.setProperty('--fs',e.target.value+'rem');
document.getElementById('lh').oninput=e=>r.setProperty('--lh',e.target.value);
document.getElementById('w').oninput=e=>r.setProperty('--measure',e.target.value+'ch');
document.getElementById('all').onclick=()=>document.querySelectorAll('details').forEach(d=>d.open=true);
document.getElementById('none').onclick=()=>document.querySelectorAll('details').forEach(d=>d.open=false);
"""


def _esc(s: Any) -> str:
    return html.escape(str(s), quote=True)


def _view_html(v: dict[str, Any]) -> str:
    badge = f'<span class="badge {_esc(v["status"])}">{_esc(_STATUS_LABEL.get(v["status"], v["status"]))}</span>'
    parts = [f"<details><summary>{_esc(v['title'])}{badge}</summary>"]
    if v["body"]:
        parts.append(f'<p class="orig">{_esc(v["body"])}</p>')
    if v["kind"] == "steps":
        parts.append("<ol>" + "".join(f"<li>{_esc(i['text'])}</li>" for i in v["items"]) + "</ol>")
    elif v["items"]:
        parts.append("<ul>")
        for it in v["items"]:
            if v["kind"] == "terminology":
                parts.append(f"<li><strong>{_esc(it['term'])}</strong>: {_esc(it['plain'])}</li>")
            elif v["kind"] == "math":
                extra = ""
                c = it.get("computed")
                if c and "probabilities" in c:
                    extra = " Computed probabilities: " + ", ".join(f"P({_esc(k)}) = {p:g}" for k, p in c["probabilities"].items())
                elif c:
                    extra = " " + _esc(c.get("note", ""))
                m = f": {_esc(it['meaning'])}" if it.get("meaning") else ""
                parts.append(f'<li><code class="math">{_esc(it["expr"])}</code>{m}{extra}</li>')
            elif v["kind"] == "connections":
                pre = ", ".join(it["prerequisites"]) or "none"
                parts.append(f"<li><strong>{_esc(it['concept'])}</strong> (builds on: {_esc(pre)})</li>")
            else:
                parts.append(f"<li><strong>{_esc(it.get('concept', ''))}</strong>: {_esc(it.get('text', ''))}</li>")
        parts.append("</ul>")
    if v["note"]:
        parts.append(f'<p class="note">{_esc(v["note"])}</p>')
    for f in v["findings"]:
        parts.append(f'<p class="note">{_esc(f["severity"])}: {_esc(f["message"])} {_esc(f.get("evidence", ""))}</p>')
    parts.append("</details>")
    return "".join(parts)


def _passage_html(p: PassageResult) -> str:
    d = p.to_dict()
    if d["kind"] == "heading":
        return f"<h2>{_esc(d['original'])}</h2>"
    claims = ""
    if d["claims"]:
        items = "".join(
            f'<li><span class="badge {"passed" if c["verdict"] == "verified" else "flagged" if c["verdict"] == "contradicted" else "warnings"}">'
            f'{_esc(c["verdict"])}</span> {_esc(c["kind"].replace("_", " "))}: {_esc(c["detail"])}</li>'
            for c in d["claims"])
        claims = f"<details><summary>Checked by simulation</summary><ul>{items}</ul></details>"
    views = "".join(_view_html(v) for v in d["views"] if v["kind"] != "original")
    return f'<article id="{_esc(d["id"])}"><p class="orig">{_esc(d["original"])}</p>{views}{claims}</article>'


def to_html(result: TransformResult, title: str = "SpeakMi Quantum reading") -> str:
    body = "".join(_passage_html(p) for p in result.passages)
    s = result.summary["claims"]
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_esc(title)}</title><style>{_CSS}</style></head><body><main>
<h1>{_esc(title)}</h1>
<div class="controls" role="group" aria-label="Reading controls">
<label>Text size <input id="fs" type="range" min="0.9" max="1.8" step="0.05" value="1.125"></label>
<label>Line spacing <input id="lh" type="range" min="1.3" max="2.2" step="0.05" value="1.7"></label>
<label>Line length <input id="w" type="range" min="40" max="90" step="2" value="68"></label>
<button id="all" type="button">Open all</button><button id="none" type="button">Close all</button>
</div>
<p class="note">The unchanged original text is always shown first. Statements checked by simulation:
{s['verified']} verified, {s['contradicted']} contradicted, {s['unverified']} not checkable.
Automated checks are safeguards, not proof of correctness.</p>
{body}
</main><script>{_JS}</script></body></html>"""
