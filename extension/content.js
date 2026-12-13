// SpeakMi Quantum content script. Builds a reading panel next to the page without changing the
// page itself. All server data is inserted with textContent, never as HTML.
(() => {
  "use strict";
  if (window.__sqxLoaded) return;
  window.__sqxLoaded = true;

  const STATUS = {
    passed: "Passed automated checks",
    warnings: "Passed with warnings",
    flagged: "Flagged: original shown",
    original: "Source text",
  };
  const VIEW_ORDER = ["plain", "steps", "terminology", "math", "connections"];

  function el(tag, attrs = {}, children = []) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "class") node.className = v;
      else if (k === "text") node.textContent = v;
      else node.setAttribute(k, v === true ? "" : String(v));
    }
    for (const c of [].concat(children)) {
      if (c === null || c === undefined) continue;
      node.append(c.nodeType ? c : document.createTextNode(String(c)));
    }
    return node;
  }

  function root() {
    let r = document.getElementById("sqx-root");
    if (!r) {
      r = el("aside", { id: "sqx-root", role: "complementary", "aria-label": "SpeakMi Quantum reading panel" });
      document.documentElement.append(r);
    }
    return r;
  }

  function applyPrefs(r, prefs) {
    r.style.setProperty("--sqx-fs", (prefs.fontSize || 1) + "rem");
    r.style.setProperty("--sqx-lh", String(prefs.lineHeight || 1.7));
    r.style.setProperty("--sqx-measure", (prefs.measure || 62) + "ch");
    r.dataset.theme = prefs.theme || "auto";
  }

  function header(r, subtitle) {
    const close = el("button", { class: "sqx-btn", type: "button", "aria-label": "Close reading panel", text: "Close" });
    close.addEventListener("click", () => r.remove());
    return el("header", { class: "sqx-head" }, [
      el("div", {}, [el("h2", { class: "sqx-title", text: "SpeakMi Quantum" }), subtitle ? el("p", { class: "sqx-sub", text: subtitle }) : null]),
      close,
    ]);
  }

  function showMessage(text, kind) {
    const r = root();
    r.replaceChildren(header(r), el("p", { class: "sqx-msg sqx-" + (kind || "info"), role: kind === "error" ? "alert" : "status", text }));
  }

  function badge(status) {
    return el("span", { class: "sqx-badge sqx-" + status, text: STATUS[status] || status });
  }

  function viewBody(v) {
    const out = [];
    if (v.body) out.push(el("p", { class: "sqx-text", text: v.body }));
    if (v.kind === "steps") {
      out.push(el("ol", { class: "sqx-list" }, v.items.map((i) => el("li", { text: i.text }))));
    } else if (v.items && v.items.length) {
      out.push(el("ul", { class: "sqx-list" }, v.items.map((it) => {
        if (v.kind === "terminology") return el("li", {}, [el("strong", { text: it.term }), ": " + it.plain]);
        if (v.kind === "math") {
          const bits = [el("code", { class: "sqx-math", text: it.expr })];
          if (it.meaning) bits.push(": " + it.meaning);
          const c = it.computed;
          if (c && c.probabilities) {
            bits.push(" Computed probabilities: " + Object.entries(c.probabilities).map(([k, p]) => "P(" + k + ") = " + p).join(", ") + ".");
          } else if (c && c.note) bits.push(" " + c.note);
          return el("li", {}, bits);
        }
        if (v.kind === "connections") {
          return el("li", {}, [el("strong", { text: it.concept }), " (builds on: " + ((it.prerequisites || []).join(", ") || "nothing else") + ")"]);
        }
        return el("li", {}, [el("strong", { text: it.concept || "" }), ": " + (it.text || "")]);
      })));
    }
    if (v.note) out.push(el("p", { class: "sqx-note", text: v.note }));
    for (const f of v.findings || []) {
      out.push(el("p", { class: "sqx-note", text: f.severity + ": " + f.message + (f.evidence ? " (" + f.evidence + ")" : "") }));
    }
    return out;
  }

  function claimList(claims) {
    const cls = { verified: "passed", contradicted: "flagged", unverified: "warnings" };
    return el("ul", { class: "sqx-list" }, claims.map((c) =>
      el("li", {}, [el("span", { class: "sqx-badge sqx-" + (cls[c.verdict] || "warnings"), text: c.verdict }), " " + c.kind.replace(/_/g, " ") + ": " + c.detail])));
  }

  function passageCard(p) {
    if (p.kind === "heading") return el("h3", { class: "sqx-heading", text: p.original });
    const card = el("article", { class: "sqx-card", id: "sqx-" + p.id }, [el("p", { class: "sqx-text sqx-original", text: p.original })]);
    if (p.needs_review) {
      card.append(el("p", { class: "sqx-msg sqx-error", role: "note", text: "Review suggested: a check failed or a statement did not match the simulation." }));
    }
    const views = p.views.filter((v) => v.kind !== "original")
      .sort((a, b) => VIEW_ORDER.indexOf(a.kind) - VIEW_ORDER.indexOf(b.kind));
    for (const v of views) {
      const d = el("details", { class: "sqx-details" }, [el("summary", {}, [v.title, " ", badge(v.status)]), ...viewBody(v)]);
      card.append(d);
    }
    if (p.claims && p.claims.length) {
      card.append(el("details", { class: "sqx-details" }, [el("summary", { text: "Checked by simulation" }), claimList(p.claims)]));
    }
    return card;
  }

  function render(result, prefs) {
    const r = root();
    applyPrefs(r, prefs || {});
    const s = result.summary.claims;
    const body = el("div", { class: "sqx-body" }, [
      el("p", { class: "sqx-note", text: "Your original text is always shown first. Statements checked by simulation: " + s.verified + " verified, " + s.contradicted + " contradicted, " + s.unverified + " not checkable. Automated checks are safeguards, not proof of correctness." }),
      ...result.passages.map(passageCard),
    ]);
    const controls = el("div", { class: "sqx-controls", role: "group", "aria-label": "Disclosure" }, [
      (() => { const b = el("button", { class: "sqx-btn", type: "button", text: "Open all" }); b.addEventListener("click", () => r.querySelectorAll("details").forEach((d) => { d.open = true; })); return b; })(),
      (() => { const b = el("button", { class: "sqx-btn", type: "button", text: "Close all" }); b.addEventListener("click", () => r.querySelectorAll("details").forEach((d) => { d.open = false; })); return b; })(),
    ]);
    r.replaceChildren(header(r, result.summary.passages + " passages"), controls, body);
    r.querySelector(".sqx-btn")?.focus({ preventScroll: true });
  }

  function collect(scope) {
    if (scope === "selection") {
      const text = String(window.getSelection() || "").trim();
      return { text };
    }
    const main = document.querySelector("main, article, [role='main']") || document.body;
    return { html: main.outerHTML };
  }

  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") document.getElementById("sqx-root")?.remove();
  });

  browser.runtime.onMessage.addListener((msg) => {
    if (!msg || typeof msg.type !== "string") return undefined;
    if (msg.type === "sqx-collect") return Promise.resolve(collect(msg.scope));
    if (msg.type === "sqx-message") { showMessage(msg.text, msg.kind); return Promise.resolve(true); }
    if (msg.type === "sqx-render") { render(msg.result, msg.prefs); return Promise.resolve(true); }
    return undefined;
  });

  window.__sqx = { render, showMessage, collect };
})();
