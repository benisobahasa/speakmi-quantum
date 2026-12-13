import json
import threading
import urllib.error
import urllib.request
from http.server import ThreadingHTTPServer

import pytest

from speakmi_quantum import cli
from speakmi_quantum.evaluation import evaluate, format_markdown, wilson_interval
from speakmi_quantum.server import make_handler


@pytest.fixture()
def server():
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(token="secret"))
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}"
    httpd.shutdown()
    httpd.server_close()


def call(url, payload=None, token="secret", origin=None):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["X-SpeakMi-Token"] = token
    if origin:
        headers["Origin"] = origin
    data = json.dumps(payload).encode() if payload is not None else None
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data else "GET")
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read()), r.headers
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read()), e.headers


def test_health(server):
    code, body, _ = call(server + "/health")
    assert code == 200 and body["status"] == "ok"


def test_transform_endpoint_and_cors(server):
    code, body, headers = call(server + "/v1/transform", {"text": "Applying the X gate to |0> yields |1>, as expected."},
                               origin="moz-extension://abc")
    assert code == 200 and body["summary"]["claims"]["verified"] == 1
    assert headers["Access-Control-Allow-Origin"] == "moz-extension://abc"


def test_foreign_origin_gets_no_cors_header(server):
    _, _, headers = call(server + "/v1/transform", {"text": "The X gate flips |0> to |1> in a circuit."},
                         origin="https://evil.example")
    assert headers.get("Access-Control-Allow-Origin") is None


def test_token_required(server):
    code, _, _ = call(server + "/v1/transform", {"text": "x"}, token=None)
    assert code == 401


def test_bad_requests(server):
    assert call(server + "/v1/transform", {"nothing": 1})[0] == 400
    assert call(server + "/v1/transform", {"text": "hello world there", "views": ["bogus"]})[0] == 400
    assert call(server + "/nope", {"a": 1})[0] == 404


def test_verify_endpoint(server):
    code, body, _ = call(server + "/v1/verify", {
        "original": "Applying a Hadamard gate to |0> gives (|0> + |1>)/√2.",
        "candidate": "Applying a Hadamard gate to |0> gives |1>."})
    assert code == 200 and body["verdict"] == "fail"


def test_refuses_non_loopback_bind():
    from speakmi_quantum.server import serve

    with pytest.raises(SystemExit):
        serve("0.0.0.0", 0)


def test_cli_transform_and_verify(tmp_path, capsys):
    f = tmp_path / "t.txt"
    f.write_text("Applying the X gate to |0> yields |1>, as expected in this example.", encoding="utf-8")
    assert cli.main(["transform", str(f), "--format", "json"]) == 0
    assert json.loads(capsys.readouterr().out)["summary"]["claims"]["verified"] == 1
    out = tmp_path / "o.html"
    assert cli.main(["transform", str(f), "--format", "html", "-o", str(out)]) == 0
    assert "<details>" in out.read_text(encoding="utf-8")
    assert cli.main(["verify", "--original-text", "The X gate maps |0> to |1>.",
                     "--candidate-text", "The X gate maps |0> to |1>."]) == 0
    assert cli.main(["claims", str(f)]) == 0
    assert cli.main(["ontology"]) == 0


def test_html_output_escapes_content():
    from speakmi_quantum import transform_text
    from speakmi_quantum.render import to_html

    html = to_html(transform_text("The <script>alert(1)</script> gate acts on a qubit in this example."))
    assert "<script>alert(1)</script>" not in html


# ---- evaluation: these are regression gates on the bundled corpus ----------------------------


def test_wilson_interval():
    lo, hi = wilson_interval(20, 20)
    assert 0.8 < lo < 1.0 and hi == pytest.approx(1.0)
    assert wilson_interval(0, 0) == (0.0, 0.0)


@pytest.fixture(scope="module")
def report():
    return evaluate()


def test_corpus_size(report):
    d = report["dataset"]
    assert d["passages"] >= 30 and d["bad"] >= 15 and d["benign"] >= 6


def test_protected_tokens_always_preserved(report):
    assert report["pipeline"]["protected_token_preservation"]["rate"] == 1.0
    assert report["pipeline"]["equation_preservation"]["rate"] == 1.0


def test_no_flagged_plain_views_on_clean_corpus(report):
    assert report["pipeline"]["plain_view_status"]["flagged"] == 0


def test_corpus_claims_all_recognised_and_correct(report):
    c = report["claims"]
    assert c["recognised_with_expected_verdict"] == c["annotated_claims"]
    assert c["corpus_passages_with_contradicted_claim"] == []


def test_detection_and_false_positive_gates(report):
    f = report["fidelity"]
    assert f["bad_flagged_by_expected_check"]["rate"] >= 0.9
    assert f["benign_false_positive_fail"]["successes"] == 0


def test_known_misses_stay_documented(report):
    # If a future change starts catching these, update docs/LIMITATIONS.md and this test.
    assert report["fidelity"]["known_misses_caught_anyway"]["caught"] == 0


def test_markdown_report_renders(report):
    md = format_markdown(report)
    assert "95% CI" in md and "known-miss" in md.lower()
