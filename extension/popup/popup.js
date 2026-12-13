"use strict";
const $ = (id) => document.getElementById(id);
const sliders = ["fontSize", "lineHeight", "measure"];
let prefs = {};

async function load() {
  prefs = await browser.runtime.sendMessage({ type: "sqx-prefs" });
  for (const cb of document.querySelectorAll("input[name=view]")) cb.checked = prefs.views.includes(cb.value);
  for (const id of sliders) $(id).value = prefs[id];
  $("theme").value = prefs.theme;
  $("serverUrl").value = prefs.serverUrl;
  $("token").value = prefs.token || "";
  await refreshHealth();
}

async function refreshHealth() {
  const h = await browser.runtime.sendMessage({ type: "sqx-health" });
  const s = $("status");
  s.className = "status " + (h.ok ? "ok" : "down");
  s.textContent = h.ok
    ? "Local server running (version " + h.info.version + ")."
    : "Local server not reachable. Start it with: speakmi-quantum serve";
  $("read-selection").disabled = $("read-page").disabled = !h.ok;
}

async function save() {
  prefs = {
    ...prefs,
    views: [...document.querySelectorAll("input[name=view]:checked")].map((c) => c.value),
    theme: $("theme").value,
    serverUrl: $("serverUrl").value.trim(),
    token: $("token").value,
  };
  for (const id of sliders) prefs[id] = Number($(id).value);
  await browser.storage.local.set(prefs);
}

async function run(scope) {
  await save();
  $("result").textContent = "";
  const r = await browser.runtime.sendMessage({ type: "sqx-run", scope });
  if (r && r.ok) window.close();
  else $("result").textContent = (r && r.error) || "Something went wrong.";
}

document.addEventListener("change", async (e) => {
  await save();
  if (e.target.id === "serverUrl" || e.target.id === "token") await refreshHealth();
});
$("read-selection").addEventListener("click", () => run("selection"));
$("read-page").addEventListener("click", () => run("page"));
load();
