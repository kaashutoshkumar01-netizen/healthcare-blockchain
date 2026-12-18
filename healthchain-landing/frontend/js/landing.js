(function () {
  "use strict";
  var $ = function (id) { return document.getElementById(id); };
  try { var t = localStorage.getItem("hc-theme"); if (t) document.documentElement.setAttribute("data-theme", t); } catch (e) {}
  if ($("theme")) $("theme").addEventListener("click", function () {
    var cur = document.documentElement.getAttribute("data-theme");
    var dark = cur ? cur === "dark" : window.matchMedia("(prefers-color-scheme: dark)").matches;
    var next = dark ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try { localStorage.setItem("hc-theme", next); } catch (e) {}
  });
  function set(id, text, cls) { var el = $(id); el.textContent = text; el.className = "v" + (cls ? " " + cls : ""); }
  function get(url) { return fetch(url, { cache: "no-store" }).then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); }); }
  function load() {
    get("/healthz").then(function () { set("sBackend", "online", "ok"); $("sNote").textContent = ""; })
      .catch(function () { set("sBackend", "offline", "bad"); $("sNote").textContent = "The backend is not reachable. Start it, then reload this page (tools/start_everything.sh)."; });
    get("/ledger/status").then(function (d) {
      set("sBlocks", String(d.blocks));
      set("sChain", d.valid ? "intact" : "BROKEN", d.valid ? "ok" : "bad");
    }).catch(function () {});
    get("/ledger/stats").then(function (d) {
      if (d.last_timestamp) set("sLast", new Date(d.last_timestamp * 1000).toISOString().replace("T", " ").slice(0, 19));
    }).catch(function () {});
  }
  load(); setInterval(load, 10000);
})();
