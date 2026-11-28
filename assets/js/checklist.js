/* Pre-departure checklist: ticks are remembered on this device only. */
(function () {
  var form = document.getElementById("pack-form");
  if (!form) return;
  var boxes = Array.prototype.slice.call(form.querySelectorAll('input[type="checkbox"]'));
  var bar = document.getElementById("pack-bar");
  var countEl = document.getElementById("pack-count");
  var statusEl = document.getElementById("pack-status");
  var key = "cag-packing-v1";

  var meta = document.getElementById("page-meta");
  if (meta) {
    try {
      var mv = JSON.parse(meta.textContent).lastVerified;
      var lv = document.getElementById("last-verified");
      if (mv && lv) lv.textContent = mv;
    } catch (e) { /* leave the loading placeholder */ }
  }

  function save() {
    try {
      var state = {};
      boxes.forEach(function (b) { state[b.id] = b.checked; });
      localStorage.setItem(key, JSON.stringify(state));
    } catch (e) { /* private mode etc.: tool still works for the session */ }
  }

  function render() {
    var done = boxes.filter(function (b) { return b.checked; }).length;
    var total = boxes.length;
    if (bar) bar.style.width = (total ? Math.round((done * 100) / total) : 0) + "%";
    if (countEl) countEl.textContent = done + " / " + total;
    if (statusEl) {
      statusEl.textContent = done === total
        ? "All packed — have a good trip."
        : done + " of " + total + " packed";
    }
    boxes.forEach(function (b) {
      var label = b.closest("label");
      if (label) label.classList.toggle("done", b.checked);
    });
  }

  function load() {
    try {
      var raw = localStorage.getItem(key);
      if (!raw) return;
      var state = JSON.parse(raw);
      boxes.forEach(function (b) { if (state[b.id]) b.checked = true; });
    } catch (e) { /* ignore corrupt state */ }
  }

  boxes.forEach(function (b) {
    b.addEventListener("change", function () { save(); render(); });
  });
  var reset = document.getElementById("pack-reset");
  if (reset) reset.addEventListener("click", function (e) {
    e.preventDefault();
    boxes.forEach(function (b) { b.checked = false; });
    save(); render();
  });
  var all = document.getElementById("pack-all");
  if (all) all.addEventListener("click", function (e) {
    e.preventDefault();
    boxes.forEach(function (b) { b.checked = true; });
    save(); render();
  });

  load();
  render();
})();
