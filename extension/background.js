// SpeakMi Quantum background script.
// Talks only to the local server (default http://127.0.0.1:8765). Page text is sent there and
// nowhere else; nothing is stored except display preferences.
"use strict";

const DEFAULTS = {
  serverUrl: "http://127.0.0.1:8765",
  token: "",
  views: ["plain", "steps", "terminology", "math", "connections"],
  fontSize: 1.0,
  lineHeight: 1.7,
  measure: 62,
  theme: "auto",
};
const MAX_CHARS = 900000;

async function getPrefs() {
  const stored = await browser.storage.local.get(DEFAULTS);
  return { ...DEFAULTS, ...stored };
}

function endpoint(prefs, path) {
  const base = prefs.serverUrl.replace(/\/+$/, "");
  if (!/^http:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/.test(base)) {
    throw new Error("The server address must be on this computer (127.0.0.1 or localhost).");
  }
  return base + path;
}

async function health() {
  const prefs = await getPrefs();
  try {
    const r = await fetch(endpoint(prefs, "/health"), { cache: "no-store" });
    if (!r.ok) throw new Error("HTTP " + r.status);
    return { ok: true, info: await r.json() };
  } catch (err) {
    return { ok: false, error: String(err.message || err) };
  }
}

async function transform(payload) {
  const prefs = await getPrefs();
  const headers = { "Content-Type": "application/json" };
  if (prefs.token) headers["X-SpeakMi-Token"] = prefs.token;
  const body = JSON.stringify({ ...payload, views: prefs.views });
  const r = await fetch(endpoint(prefs, "/v1/transform"), { method: "POST", headers, body });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.error || "The local server answered with HTTP " + r.status);
  return data;
}

async function run(scope) {
  const [tab] = await browser.tabs.query({ active: true, currentWindow: true });
  if (!tab || tab.id === undefined) throw new Error("No active tab.");
  await browser.scripting.insertCSS({ target: { tabId: tab.id }, files: ["panel.css"] });
  await browser.scripting.executeScript({ target: { tabId: tab.id }, files: ["content.js"] });
  const prefs = await getPrefs();
  const collected = await browser.tabs.sendMessage(tab.id, { type: "sqx-collect", scope });
  if (!collected || (!collected.text && !collected.html)) {
    const msg = scope === "selection"
      ? "Select some text on the page first."
      : "Nothing readable was found on this page.";
    await browser.tabs.sendMessage(tab.id, { type: "sqx-message", text: msg, kind: "info" });
    return { ok: false, error: msg };
  }
  const payload = collected.html ? { html: collected.html.slice(0, MAX_CHARS) } : { text: collected.text.slice(0, MAX_CHARS) };
  await browser.tabs.sendMessage(tab.id, { type: "sqx-message", text: "Reading…", kind: "info" });
  try {
    const result = await transform(payload);
    await browser.tabs.sendMessage(tab.id, { type: "sqx-render", result, prefs });
    return { ok: true };
  } catch (err) {
    const text = /Failed to fetch|NetworkError/i.test(String(err))
      ? "The local server is not running. Start it with: speakmi-quantum serve"
      : String(err.message || err);
    await browser.tabs.sendMessage(tab.id, { type: "sqx-message", text, kind: "error" });
    return { ok: false, error: text };
  }
}

browser.runtime.onMessage.addListener((msg) => {
  if (!msg || typeof msg.type !== "string") return undefined;
  if (msg.type === "sqx-health") return health();
  if (msg.type === "sqx-run") return run(msg.scope === "selection" ? "selection" : "page");
  if (msg.type === "sqx-prefs") return getPrefs();
  return undefined;
});
