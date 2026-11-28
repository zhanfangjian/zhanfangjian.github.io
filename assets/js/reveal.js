/* Scroll-reveal: adds a `.js` marker, then fades blocks in as they enter the viewport.
   Disabled automatically when the visitor prefers reduced motion or lacks
   IntersectionObserver support. */
(function () {
  var doc = document.documentElement;
  doc.classList.add("js");

  var reduce = window.matchMedia &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  if (reduce || !("IntersectionObserver" in window)) {
    doc.classList.add("no-motion");
    return;
  }

  var selector = ".section, .faq-section, .callout, .tool";
  var blocks = Array.prototype.slice.call(document.querySelectorAll(selector));
  blocks = blocks.filter(function (el) {
    return !el.closest(".hero") && !el.closest("[data-no-reveal]");
  });

  blocks.forEach(function (el, i) {
    el.setAttribute("data-reveal", "");
    el.style.transitionDelay = (Math.min(i % 6, 5) * 55) + "ms";
  });

  var observer = new IntersectionObserver(function (entries) {
    entries.forEach(function (entry) {
      if (!entry.isIntersecting) return;
      entry.target.classList.add("revealed");
      observer.unobserve(entry.target);
    });
  }, { rootMargin: "0px 0px -6% 0px", threshold: 0.06 });

  blocks.forEach(function (el) { observer.observe(el); });
})();
