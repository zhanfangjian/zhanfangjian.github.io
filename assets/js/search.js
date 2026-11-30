/* Site search: loads the generated index (assets/data/search-index.json) and
   ranks pages by query-term hits (title > description > body text).
   Results are built with DOM APIs only, so queries can never inject markup. */
(function () {
  "use strict";

  var form = document.getElementById("search-form");
  if (!form) return;
  var input = document.getElementById("q");
  var out = document.getElementById("results");
  var statusEl = document.getElementById("search-status");

  var scriptEl = document.querySelector('script[src$="search.js"]');
  var DATA_URL = scriptEl
    ? new URL("../data/search-index.json", new URL(scriptEl.src)).href
    : "/assets/data/search-index.json";

  var pages = null;
  var failed = false;
  var timer = null;

  function readQuery() {
    try { return new URLSearchParams(window.location.search).get("q") || ""; } catch (e) { return ""; }
  }

  function syncUrl(q) {
    try {
      var url = new URL(window.location.href);
      if (q) url.searchParams.set("q", q); else url.searchParams.delete("q");
      window.history.replaceState(null, "", url.pathname + url.search + url.hash);
    } catch (e) {}
  }

  function words(q) {
    return String(q).toLowerCase().split(/[^a-z0-9]+/).filter(Boolean);
  }

  function count(hay, w) {
    var re = new RegExp("\\b" + w.replace(/[.*+?^${}()|[\]\\]/g, "\\$&") + "\\b", "g");
    var m = hay.match(re);
    return m ? m.length : 0;
  }

  function score(p, ws) {
    var title = p.title.toLowerCase(), desc = p.desc.toLowerCase(), text = p.text.toLowerCase();
    var s = 0;
    for (var i = 0; i < ws.length; i++) {
      s += count(title, ws[i]) * 5 + count(desc, ws[i]) * 3 + count(text, ws[i]);
    }
    return s;
  }

  function render(ws) {
    out.textContent = "";
    if (!ws.length || !pages) { statusEl.textContent = ""; return; }
    var ranked = pages.map(function (p) { return { p: p, s: score(p, ws) }; })
      .filter(function (r) { return r.s > 0; })
      .sort(function (a, b) { return b.s - a.s || a.p.title.localeCompare(b.p.title); })
      .slice(0, 10);
    if (!ranked.length) {
      statusEl.textContent = "No pages matched that query. Try fewer or more general words.";
      return;
    }
    statusEl.textContent = ranked.length + (ranked.length === 1 ? " page found." : " pages found.");
    ranked.forEach(function (r) {
      var a = document.createElement("a");
      a.className = "result-link";
      a.href = r.p.url;
      var t = document.createElement("strong"); t.textContent = r.p.title;
      var d = document.createElement("span"); d.className = "result-desc"; d.textContent = r.p.desc || "";
      var u = document.createElement("span"); u.className = "result-url"; u.textContent = r.p.url;
      a.appendChild(t); a.appendChild(d); a.appendChild(u);
      out.appendChild(a);
    });
  }

  function run() {
    if (failed) { statusEl.textContent = "Search index could not be loaded; try again later."; return; }
    if (!pages) { statusEl.textContent = "Loading index…"; return; }
    render(words(input.value));
  }

  fetch(DATA_URL)
    .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .then(function (data) {
      pages = (data && data.pages) || [];
      input.value = readQuery();
      syncUrl(input.value.trim());
      run();
    })
    .catch(function () {
      failed = true;
      statusEl.textContent = "Search index could not be loaded; try again later.";
    });

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    syncUrl(input.value.trim());
    if (pages) render(words(input.value));
  });
  input.addEventListener("input", function () {
    clearTimeout(timer);
    timer = setTimeout(run, 120);
  });
})();
