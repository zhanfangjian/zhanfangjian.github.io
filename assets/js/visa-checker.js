/* China Arrival Guide — visa / entry eligibility checker (v0.1)
   Data source: assets/data/policy.json (last verified stamp in file). */
(function () {
  "use strict";

  var form = document.getElementById("checker-form");
  if (!form) return;

  // Resolve data path relative to this script, so the tool works from any mount point.
  var scriptEl = document.querySelector('script[src$="visa-checker.js"]');
  var DATA_URL = scriptEl
    ? new URL("../data/policy.json", new URL(scriptEl.src)).href
    : "assets/data/policy.json";

  var input = document.getElementById("nationality");
  var resultRegion = document.getElementById("result");
  var datalist = document.getElementById("country-list");
  var purposeInputs = form.querySelectorAll('input[name="purpose"]');
  var transitInput = document.getElementById("transit");
  var groupInput = document.getElementById("group");
  var lastVerifiedEl = document.getElementById("last-verified");

  var ALIASES = {
    "usa": "united states", "united states of america": "united states",
    "america": "united states", "us": "united states",
    "uk": "united kingdom", "great britain": "united kingdom", "england": "united kingdom",
    "south korea": "south korea", "korea": "south korea", "republic of korea": "south korea",
    "north korea": "", // explicitly not covered
    "czech republic": "czechia", "czechia": "czechia",
    "uae": "united arab emirates", "emirates": "united arab emirates",
    "russian federation": "russia",
    "bosnia": "bosnia and herzegovina",
    "macedonia": "north macedonia",
    "east timor": "timor-leste"
  };

  var policy = null;

  function normalise(s) {
    if (!s) return "";
    return String(s).toLowerCase()
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .replace(/[^a-z0-9]+/g, " ")
      .trim();
  }

  function canonicalCountry(name) {
    var n = normalise(name);
    if (!n) return "";
    if (Object.prototype.hasOwnProperty.call(ALIASES, n)) return ALIASES[n];
    return n;
  }

  function inList(list, name) {
    var c = canonicalCountry(name);
    if (!c) return false;
    return list.some(function (item) {
      var en = typeof item === "string" ? item : item.en;
      return normalise(en) === c;
    });
  }

  function findEntry(list, name) {
    var c = canonicalCountry(name);
    return list.find(function (item) {
      var en = typeof item === "string" ? item : item.en;
      return normalise(en) === c;
    }) || null;
  }

  function selectedPurpose() {
    for (var i = 0; i < purposeInputs.length; i++) {
      if (purposeInputs[i].checked) return purposeInputs[i].value;
    }
    return "tourism";
  }

  function escapeHtml(s) {
    return String(s).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }

  function buildDatalist() {
    if (!policy || !datalist) return;
    var seen = {};
    var names = [];
    policy.unilateralVisaFree.countries.forEach(function (c) {
      var k = normalise(c.en); if (!seen[k]) { seen[k] = 1; names.push(c.en); }
    });
    policy.transit240.countries.forEach(function (c) {
      var k = normalise(c.en); if (!seen[k]) { seen[k] = 1; names.push(c.en); }
    });
    (policy.regional.find(function (r) { return r.id === "hainan-30"; }).countries || []).forEach(function (en) {
      var k = normalise(en); if (!seen[k]) { seen[k] = 1; names.push(en); }
    });
    names.sort();
    datalist.innerHTML = names.map(function (n) { return '<option value="' + escapeHtml(n) + '"></option>'; }).join("");
  }

  function render() {
    var raw = input.value.trim();
    var country = canonicalCountry(raw);
    resultRegion.innerHTML = "";

    if (!policy) {
      resultRegion.appendChild(notice("warn", "Tool data unavailable",
        "<p>We could not load the policy dataset, so eligibility cannot be checked right now. Please check back shortly, or read the official sources listed in the methodology page.</p>", null, null));
      return;
    }

    if (!raw) {
      resultRegion.appendChild(notice("warn", "Enter your country", "Start by typing the country that issued your passport."));
      return;
    }

    var un = policy.unilateralVisaFree;
    var tr = policy.transit240;
    var hainan = policy.regional.find(function (r) { return r.id === "hainan-30"; });
    var purpose = selectedPurpose();
    var transiting = transitInput.checked;

    var matched = [];

    var unEntry = findEntry(un.countries, raw);
    if (unEntry) {
      var allowed = (un.allowedPurposes || []).indexOf(purpose) !== -1;
      var body =
        "<p>You can enter China <strong>without a visa for up to " + un.maxDays + " days</strong> on an ordinary passport.</p>" +
        "<ul class='tight'><li>Counted from 00:00 on the day after entry.</li>" +
        "<li>Allowed purposes include tourism, business, family visits, exchange visits and transit.</li></ul>";
      if (!allowed) {
        body += "<p><strong>Note:</strong> your stated purpose (<em>" + escapeHtml(purpose) +
          "</em>) is generally <strong>not</strong> covered by this waiver; work, study and journalism usually require a visa obtained in advance.</p>";
      }
      resultRegion.appendChild(notice(allowed ? "ok" : "warn", un.title, body, un.source, un.countryCount + " countries"));
      matched.push("unilateral");
    }

    var trEntry = findEntry(tr.countries, raw);
    if (trEntry && transiting) {
      resultRegion.appendChild(notice("info", tr.title,
        "<p>Available only if you are <strong>transiting China to a third country or region</strong> with a confirmed onward ticket, entering through one of " + tr.openPorts + " designated open ports.</p>" +
        "<p>Stay limit: <strong>" + tr.maxHours + " hours (" + tr.maxDays + " days)</strong>, across " + tr.provinces + " provinces.</p>",
        tr.source, tr.countryCount + " countries"));
      matched.push("transit240");
    } else if (trEntry && !transiting) {
      resultRegion.appendChild(notice("info", "240-hour transit is not applicable to your trip",
        "<p>Your country is on the 240-hour visa-free transit list, but this waiver requires travelling <em>through</em> China to a third country or region. A direct return trip does not qualify.</p>",
        tr.source, null));
      matched.push("transit240-info");
    }

    var hainanMatch = (hainan && hainan.countries || []).some(function (en) {
      return normalise(en) === country;
    });
    if (hainanMatch) {
      resultRegion.appendChild(notice("info", hainan.title,
        "<p>If your destination is Hainan, you may enter without a visa for up to <strong>" + hainan.maxDays + " days</strong>, entering and leaving through Hainan ports and staying within Hainan Province.</p>",
        hainan.source, hainan.countryCount + " countries"));
      matched.push("hainan");
    }

    if (groupInput && groupInput.checked) {
      var groups = (policy.regional || []).filter(function (r) { return r.id !== "hainan-30"; });
      groups.forEach(function (g) {
        resultRegion.appendChild(notice("info", g.title,
          "<p>Up to <strong>" + g.maxDays + " days</strong> for an organised tour group. " + escapeHtml(g.condition || "") + "</p>" +
          "<p><em>Eligibility depends on your nationality and travel documents, and these schemes must be arranged through a Chinese travel agency before travel.</em></p>",
          g.source, null));
        matched.push(g.id);
      });
    }

    if (matched.length === 0) {
      resultRegion.appendChild(notice("warn", "No general visa-free entry found",
        "<p>We could not match <strong>" + escapeHtml(raw) + "</strong> to China's current unilateral visa-free list, the 240-hour transit list, or the Hainan 30-day list.</p>" +
        "<p>In most cases this means a visa is required. Apply through the Chinese embassy or consulate in your country, or check the official channels below.</p>",
        null, null));
    }

    resultRegion.appendChild(notice("info", "Verify before you travel",
      "<p>Entry rules change frequently and border officers have final discretion. Confirm your specific case against official sources:</p>" +
      "<ul class='tight'><li>National Immigration Administration: nia.gov.cn</li>" +
      "<li>Chinese embassy / consulate in your country</li>" +
      "<li>Your airline's entry requirements desk before departure</li></ul>" +
      "<p class='meta'>Dataset last verified " + escapeHtml(policy.meta.lastVerified) + ". This tool is an editorial guide, not legal advice.</p>",
      null, null));
  }

  function notice(kind, title, html, sourceUrl, badge) {
    var el = document.createElement("div");
    el.className = "notice " + kind;
    var badgeHtml = badge ? " <span class='pill'>" + escapeHtml(badge) + "</span>" : "";
    el.innerHTML = "<h3>" + escapeHtml(title) + badgeHtml + "</h3>" + html +
      (sourceUrl ? "<p class='meta'>Source: <a href='" + escapeHtml(sourceUrl) + "' rel='noopener nofollow' target='_blank'>" + escapeHtml(sourceUrl) + "</a></p>" : "");
    return el;
  }

  function boot() {
    fetch(DATA_URL)
      .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
      .then(function (data) {
        policy = data;
        buildDatalist();
        if (lastVerifiedEl) lastVerifiedEl.textContent = policy.meta.lastVerified;
      })
      .catch(function () {
        resultRegion.innerHTML = "";
        resultRegion.appendChild(notice("warn", "Tool data unavailable",
          "<p>We could not load the policy dataset. Please check back shortly, or read the official sources listed in the methodology page.</p>", null, null));
      });
  }

  form.addEventListener("submit", function (e) { e.preventDefault(); render(); });
  input.addEventListener("input", function () { if (resultRegion.dataset.live === "1") render(); });
  var liveToggle = document.getElementById("live");
  if (liveToggle) liveToggle.addEventListener("change", function () {
    resultRegion.dataset.live = liveToggle.checked ? "1" : "0";
    if (liveToggle.checked) render();
  });

  boot();
})();
