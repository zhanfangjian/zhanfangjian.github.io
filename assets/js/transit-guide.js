/* Renders the 240-hour transit guide from the single policy dataset. */
(function () {
  var script = document.currentScript;
  if (!script) return;
  var url = new URL("../data/policy.json", script.src).href;

  function set(id, text) {
    var el = document.getElementById(id);
    if (el) el.textContent = text;
  }

  function renderList(id, items, mapper) {
    var el = document.getElementById(id);
    if (!el || !Array.isArray(items)) return;
    items.forEach(function (item) {
      var li = document.createElement("li");
      li.textContent = mapper ? mapper(item) : String(item);
      el.appendChild(li);
    });
  }

  fetch(url)
    .then(function (r) { return r.ok ? r.json() : Promise.reject(new Error("HTTP " + r.status)); })
    .then(function (d) {
      var t = d.transit240 || {};
      set("lv-verified", (d.meta && d.meta.lastVerified) || "");
      set("lv-verified-2", (d.meta && d.meta.lastVerified) || "");
      set("lv-countries", t.countryCount != null ? String(t.countryCount) : "");
      set("lv-countries-2", t.countryCount != null ? String(t.countryCount) : "");
      set("lv-provinces", t.provinces != null ? String(t.provinces) : "");
      set("lv-provinces-2", t.provinces != null ? String(t.provinces) : "");
      set("lv-ports", t.openPorts != null ? String(t.openPorts) : "");
      set("lv-days", t.maxDays != null ? String(t.maxDays) : "");
      set("lv-days-2", t.maxDays != null ? String(t.maxDays) : "");
      set("lv-hours", t.maxHours != null ? String(t.maxHours) : "");
      renderList("lv-country-list", t.countries, function (c) { return c.en + " (" + c.zh + ")"; });
      renderList("lv-requires", t.requires);
      var cond = document.getElementById("lv-condition");
      if (cond && t.condition) cond.textContent = t.condition;
    })
    .catch(function () {
      var box = document.getElementById("lv-data-error");
      if (box) box.hidden = false;
    });
})();
