// Smoke test: load content.js into jsdom with a stubbed `browser`, render a real server payload
// and check structure, safety (no HTML injection) and the message/close behaviour.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { JSDOM } from "jsdom";

const src = readFileSync(new URL("../content.js", import.meta.url), "utf8");

function setup() {
  const dom = new JSDOM("<!doctype html><main><p>hello</p></main>", { runScripts: "outside-only", pretendToBeVisual: true });
  dom.window.browser = { runtime: { onMessage: { addListener() {} } } };
  dom.window.eval(src);
  return dom;
}

const payload = {
  summary: { passages: 2, needs_review: 1, claims: { verified: 1, contradicted: 0, unverified: 0 } },
  passages: [
    { id: "p1", kind: "heading", original: "Gates", views: [], claims: [], needs_review: false },
    {
      id: "p2", kind: "paragraph", heading: "Gates", needs_review: true,
      original: "Applying a Hadamard gate to |0> gives (|0> + |1>)/√2. <img src=x onerror=alert(1)>",
      views: [
        { kind: "original", title: "Original text", body: "x", items: [], status: "original", findings: [], note: "" },
        { kind: "plain", title: "Plain-language version", body: "Plain <b>text</b>", status: "passed", note: "", findings: [],
          items: [{ concept: "Hadamard gate", text: "It turns |0> into an equal combination.", source: "ontology" }] },
        { kind: "steps", title: "Step by step", body: "", status: "passed", note: "verbatim", findings: [], items: [{ n: 1, text: "Step one" }] },
        { kind: "math", title: "Mathematical context", body: "", status: "passed", note: "", findings: [],
          items: [{ kind: "equation", expr: "|+> = (|0> + |1>)/√2", meaning: null, computed: { probabilities: { "0": 0.5, "1": 0.5 }, amplitudes: {} } }] },
      ],
      claims: [{ kind: "gate_action", verdict: "verified", detail: "matches simulation", text: "", key: "" }],
    },
  ],
};

test("renders passages, views, claims and computed probabilities", () => {
  const dom = setup();
  dom.window.__sqx.render(payload, { fontSize: 1.2, lineHeight: 1.9, measure: 60, theme: "dark" });
  const root = dom.window.document.getElementById("sqx-root");
  assert.ok(root);
  assert.equal(root.dataset.theme, "dark");
  assert.equal(root.querySelectorAll("article").length, 1);
  assert.equal(root.querySelectorAll("h3").length, 1);
  assert.equal(root.querySelectorAll("details").length, 4); // plain, steps, math, claims
  assert.match(root.textContent, /P\(0\) = 0\.5/);
  assert.match(root.textContent, /1 verified/);
  assert.match(root.textContent, /Review suggested/);
});

test("never interprets server text as HTML", () => {
  const dom = setup();
  dom.window.__sqx.render(payload, {});
  const root = dom.window.document.getElementById("sqx-root");
  assert.equal(root.querySelectorAll("img").length, 0);
  assert.equal(root.querySelectorAll("b").length, 0);
  assert.ok(root.textContent.includes("<img src=x onerror=alert(1)>"));
});

test("shows messages and closes", () => {
  const dom = setup();
  dom.window.__sqx.showMessage("The local server is not running.", "error");
  const root = dom.window.document.getElementById("sqx-root");
  assert.equal(root.querySelector('[role="alert"]').textContent, "The local server is not running.");
  root.querySelector("button").click();
  assert.equal(dom.window.document.getElementById("sqx-root"), null);
});

test("collects the selection or the main content", () => {
  const dom = setup();
  assert.match(dom.window.__sqx.collect("page").html, /<main>/);
  assert.equal(dom.window.__sqx.collect("selection").text, "");
});
