"""Local HTTP API used by the browser extension.

Binds to the loopback interface only (unless ``--allow-remote`` is given), stores nothing,
never logs request bodies, and limits request size. The extension talks to it from its background
script, so page content never leaves the user's machine.
"""

from __future__ import annotations

import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from . import __version__
from .fidelity import check_transformation
from .pipeline import TransformOptions, transform_html, transform_text
from .views import ALL_VIEWS

MAX_BODY = 1_000_000  # bytes
MAX_PASSAGES = 200
_ALLOWED_ORIGIN_PREFIXES = ("moz-extension://", "chrome-extension://", "http://127.0.0.1", "http://localhost")


def handle_transform(payload: dict[str, Any]) -> dict[str, Any]:
    views = payload.get("views") or list(ALL_VIEWS)
    if not isinstance(views, list) or not all(isinstance(v, str) and v in ALL_VIEWS for v in views):
        raise ValueError(f"views must be a list drawn from {list(ALL_VIEWS)}")
    opts = TransformOptions(views=tuple(views))
    if isinstance(payload.get("html"), str):
        res = transform_html(payload["html"], opts)
    elif isinstance(payload.get("text"), str):
        res = transform_text(payload["text"], opts)
    else:
        raise ValueError("provide 'text' or 'html'")
    if len(res.passages) > MAX_PASSAGES:
        raise ValueError(f"too many passages (max {MAX_PASSAGES}); send a smaller selection")
    return res.to_dict()


def handle_verify(payload: dict[str, Any]) -> dict[str, Any]:
    o, c = payload.get("original"), payload.get("candidate")
    if not isinstance(o, str) or not isinstance(c, str):
        raise ValueError("provide 'original' and 'candidate' strings")
    return check_transformation(o, c).to_dict()


def make_handler(token: str | None) -> type[BaseHTTPRequestHandler]:
    class Handler(BaseHTTPRequestHandler):
        server_version = f"speakmi-quantum/{__version__}"

        def log_message(self, fmt: str, *args: Any) -> None:  # no bodies, no content
            print(f"{self.command} {self.path.split('?')[0]} -> {args[1] if len(args) > 1 else ''}")

        def _cors(self) -> None:
            origin = self.headers.get("Origin", "")
            if origin.startswith(_ALLOWED_ORIGIN_PREFIXES):
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-SpeakMi-Token")
            self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")

        def _send(self, code: int, obj: Any) -> None:
            data = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            self._cors()
            self.end_headers()
            self.wfile.write(data)

        def _authorised(self) -> bool:
            return token is None or self.headers.get("X-SpeakMi-Token") == token

        def do_OPTIONS(self) -> None:
            self.send_response(204)
            self._cors()
            self.end_headers()

        def do_GET(self) -> None:
            if self.path == "/health":
                self._send(200, {"status": "ok", "version": __version__, "views": list(ALL_VIEWS)})
            else:
                self._send(404, {"error": "not found"})

        def do_POST(self) -> None:
            if not self._authorised():
                return self._send(401, {"error": "missing or wrong X-SpeakMi-Token"})
            try:
                length = int(self.headers.get("Content-Length", "0"))
            except ValueError:
                return self._send(400, {"error": "bad Content-Length"})
            if length <= 0 or length > MAX_BODY:
                return self._send(413, {"error": f"body must be 1..{MAX_BODY} bytes"})
            try:
                payload = json.loads(self.rfile.read(length).decode("utf-8"))
                if not isinstance(payload, dict):
                    raise ValueError("JSON object expected")
                if self.path == "/v1/transform":
                    return self._send(200, handle_transform(payload))
                if self.path == "/v1/verify":
                    return self._send(200, handle_verify(payload))
                return self._send(404, {"error": "not found"})
            except (ValueError, json.JSONDecodeError, UnicodeDecodeError) as exc:
                return self._send(400, {"error": str(exc)})

    return Handler


def serve(host: str = "127.0.0.1", port: int = 8765, token: str | None = None, allow_remote: bool = False) -> None:
    if host not in {"127.0.0.1", "localhost", "::1"} and not allow_remote:
        raise SystemExit("Refusing to bind to a non-loopback address without --allow-remote.")
    httpd = ThreadingHTTPServer((host, port), make_handler(token))
    print(f"SpeakMi Quantum local server on http://{host}:{port} (Ctrl+C to stop). Nothing is stored or logged.")
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nstopped")
    finally:
        httpd.server_close()
