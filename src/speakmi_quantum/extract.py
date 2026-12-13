"""HTML content extraction using only the standard library.

Extracts headings, paragraphs and list items as :class:`Passage` objects. Mathematics is kept as
text so that protected-token handling can see it: ``<math>`` elements yield their TeX annotation
(``$...$``) when present, else their ``alttext``, else their visible text; ``<sub>``/``<sup>``
become ``_x`` / ``^x``. Scripts, styles, navigation and code blocks are skipped.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from html.parser import HTMLParser

_BLOCK = {"p", "li", "blockquote", "dd", "dt", "figcaption", "caption", "td", "th"}
_HEADING = {"h1", "h2", "h3", "h4", "h5", "h6"}
_SKIP = {"script", "style", "noscript", "nav", "header", "footer", "aside", "pre", "svg", "template", "form"}


@dataclass
class Passage:
    id: str
    kind: str  # heading | paragraph | list_item | other
    text: str
    heading: str | None = None
    tag: str = "p"
    index: int = 0
    attrs: dict[str, str] = field(default_factory=dict)


class _Extractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.passages: list[Passage] = []
        self._buf: list[str] = []
        self._tag: str | None = None
        self._skip_depth = 0
        self._current_heading: str | None = None
        self._math_depth = 0
        self._math_alt = ""
        self._math_tex = ""
        self._math_text: list[str] = []
        self._in_annotation = False
        self._count = 0

    # -- helpers -------------------------------------------------------------------------
    def _flush(self) -> None:
        if self._tag is None:
            return
        text = re.sub(r"\s+", " ", "".join(self._buf)).strip()
        self._buf, tag, self._tag = [], self._tag, None
        if not text or len(text) < 2:
            return
        kind = "heading" if tag in _HEADING else ("list_item" if tag == "li" else "paragraph")
        if kind == "heading":
            self._current_heading = text
        self._count += 1
        self.passages.append(Passage(f"p{self._count}", kind, text, self._current_heading, tag, self._count))

    # -- parser callbacks ----------------------------------------------------------------
    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: (v or "") for k, v in attrs}
        if tag in _SKIP:
            self._skip_depth += 1
            return
        if self._skip_depth:
            return
        if tag == "math":
            self._math_depth += 1
            if self._math_depth == 1:
                self._math_alt = a.get("alttext", "")
                self._math_tex, self._math_text = "", []
            return
        if self._math_depth:
            if tag == "annotation" and "tex" in a.get("encoding", "").lower():
                self._in_annotation = True
            return
        if tag in _BLOCK or tag in _HEADING:
            self._flush()
            self._tag = tag
        elif tag == "br" and self._tag:
            self._buf.append(" ")
        elif tag == "sub" and self._tag:
            self._buf.append("_")
        elif tag == "sup" and self._tag:
            self._buf.append("^")

    def handle_endtag(self, tag: str) -> None:
        if tag in _SKIP:
            self._skip_depth = max(0, self._skip_depth - 1)
            return
        if self._skip_depth:
            return
        if tag == "math" and self._math_depth:
            self._math_depth -= 1
            if self._math_depth == 0 and self._tag:
                tex = self._math_tex.strip() or self._math_alt.strip()
                if tex:
                    self._buf.append(f" ${tex}$ ")
                else:
                    self._buf.append(" " + "".join(self._math_text).strip() + " ")
            return
        if self._math_depth:
            if tag == "annotation":
                self._in_annotation = False
            return
        if tag in _BLOCK or tag in _HEADING:
            self._flush()

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        if self._math_depth:
            if self._in_annotation:
                self._math_tex += data
            else:
                self._math_text.append(data)
            return
        if self._tag:
            self._buf.append(data)


def extract_passages(html: str, *, min_words: int = 1) -> list[Passage]:
    ex = _Extractor()
    ex.feed(html)
    ex._flush()
    out = [p for p in ex.passages if len(p.text.split()) >= min_words]
    return out
