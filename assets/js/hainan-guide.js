/* Renders the Hainan 30-day visa-free guide from the single policy dataset. */
(function () {
  var script = document.currentScript;
  if (!script) return;
  var url = new URL("../data/policy.json", script.src).href;

  function set(id, text) {
    var el = document.getElementById(id);
    if (el) el.textContent = text;
  }

  fetch(url)
    .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("HTTP " + r.status)); })
    .then(function (d) {
      var h = null;
      (d.regional || []).forEach(function (item) { if (item.id === "hainan-30") h = item; });
      if (!h) throw new Error("hainan-30 not found");
      set("hv-verified", (d.meta && d.meta.lastVerified) || "");
      set("hv-countries", h.countryCount != null ? String(h.countryCount) : "");
      set("hv-countries-2", h.countryCount != null ? String(h.countryCount) : "");
      set("hv-days", h.maxDays != null ? String(h.maxDays) : "");
      set("hv-days-2", h.maxDays != null ? String(h.maxDays) : "");
      set("hv-condition", h.condition || "");
      var list = document.getElementById("hv-country-list");
      if (list && Array.isArray(h.countries)) {
        h.countries.forEach(function (c) {
          var li = document.createElement("li");
          li.textContent = c;
          list.appendChild(li);
        });
      }
    })
    .catch(function () {
      var box = document.getElementById("hv-data-error");
      if (box) box.hidden = false;
    });
})();
