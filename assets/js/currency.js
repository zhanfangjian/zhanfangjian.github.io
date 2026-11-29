/* Currency converter: reads the site's single rates dataset (assets/data/rates.json)
   with an embedded fallback copy so the tool still works if the fetch fails. */
(function () {
  var FALLBACK = {
    base: "CNY",
    date: "2026-11-26",
    source: "Frankfurter (European Central Bank reference rates)",
    rates: { AUD: 0.22628, CAD: 0.21365, EUR: 0.13681, GBP: 0.11458, HKD: 1.1767,
             JPY: 23.912, KRW: 201.89, SGD: 0.19376, USD: 0.15015 }
  };

  var amountEl = document.getElementById("amount");
  var fromEl = document.getElementById("from");
  var toEl = document.getElementById("to");
  var outEl = document.getElementById("fx-result");
  var noteEl = document.getElementById("fx-note");
  var verifiedEl = document.getElementById("last-verified");
  var form = document.getElementById("currency-form");
  if (!form) return;

  var state = { base: FALLBACK.base, rates: FALLBACK.rates, date: FALLBACK.date, source: FALLBACK.source };

  function fmt(value, code) {
    var digits = /^(JPY|KRW)$/.test(code) ? 0 : 2;
    return new Intl.NumberFormat("en-US", { maximumFractionDigits: digits }).format(value);
  }

  function fmtUnit(value) {
    // FX convention: enough precision to be useful without implying false precision.
    return new Intl.NumberFormat("en-US", { maximumFractionDigits: Math.abs(value) >= 100 ? 2 : 4 }).format(value);
  }

  function convert() {
    var amount = parseFloat(amountEl.value);
    if (!isFinite(amount)) { outEl.textContent = ""; if (noteEl) noteEl.textContent = ""; return; }
    var from = fromEl.value, to = toEl.value;
    // rates are expressed as base -> X, so the base currency itself converts at 1.
    var rFrom = state.rates[from] != null ? state.rates[from] : (from === state.base ? 1 : null);
    var rTo = state.rates[to] != null ? state.rates[to] : (to === state.base ? 1 : null);
    if (!rFrom || !rTo) { outEl.textContent = "Rate unavailable for that pair."; return; }
    var cny = amount / rFrom;          // rates are expressed as CNY -> X
    var result = cny * rTo;
    // Unit rate is a property of the pair, not of the amount: it must stay
    // truthful when the amount is 0 (or tiny), so never derive it from cny.
    var unit = rTo / rFrom;
    outEl.innerHTML =
      "<strong>" + fmt(amount, from) + " " + from + "</strong> <span class=\"eq\">=</span> " +
      "<strong>" + fmt(result, to) + " " + to + "</strong>" +
      "<span class=\"rate-line\">1 " + from + " = " + fmtUnit(unit) + " " + to + "</span>";
    if (noteEl) {
      noteEl.textContent = "Reference rate dated " + state.date + " · source: " + state.source +
        " · not a live market or merchant rate.";
    }
  }

  function boot(data) {
    if (data && data.rates && data.date) {
      state.base = data.base || FALLBACK.base;
      state.rates = data.rates;
      state.date = data.date;
      state.source = data.source || FALLBACK.source;
    }
    if (verifiedEl) verifiedEl.textContent = state.date;
    [amountEl, fromEl, toEl].forEach(function (el) { el.addEventListener("input", convert); });
    form.addEventListener("submit", function (e) { e.preventDefault(); convert(); });
    convert();
  }

  if (window.fetch) {
    fetch("/assets/data/rates.json").then(function (r) { return r.ok ? r.json() : null; })
      .then(function (data) { boot(data); })
      .catch(function () { boot(null); });
  } else {
    boot(null);
  }
})();
