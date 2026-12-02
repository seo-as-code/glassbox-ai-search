/* AI Search Diagnostic Lab — Research Interface
   Generic, dependency-free client-side filter/search + cross-page
   deep-linking. Hand-written (not generated) — used by chunks.html,
   evidence.html, documents.html, relevance.html.

   Convention:
   - A filter control (input[type=search] or select) carries
     data-filter="<key>".
   - A filterable item carries data-filterable and, for each key it
     can be filtered on, data-<key>="<value>" (lowercased). A value can
     be a "|"-joined list (e.g. data-evidence-type="evidence|claim")
     when an item legitimately has more than one — e.g. a chunk with
     several evidence annotations of different types — and it matches
     the filter if ANY of the piped values equals the selected one.
   - A free-text search control uses data-filter="q" and matches
     against the item's data-search attribute (or its text content
     if data-search is absent).
   - On load, query-string params (?entity=HOTEL_001) pre-fill any
     control whose data-filter matches the param name, so other pages
     can deep-link straight into a filtered view.
   - The URL is kept in sync via replaceState so a filtered view can
     be bookmarked/shared even though this is a static site. */
(function () {
  "use strict";

  function normalize(v) {
    return (v || "").toString().trim().toLowerCase();
  }

  function initFilterGroup(root) {
    var controls = Array.prototype.slice.call(root.querySelectorAll("[data-filter]"));
    var items = Array.prototype.slice.call(root.querySelectorAll("[data-filterable]"));
    var countEl = root.querySelector("[data-filter-count]");
    if (!controls.length || !items.length) return;

    var params = new URLSearchParams(window.location.search);
    controls.forEach(function (ctrl) {
      var key = ctrl.getAttribute("data-filter");
      if (params.has(key)) {
        ctrl.value = params.get(key);
      }
    });

    function apply() {
      var state = {};
      controls.forEach(function (ctrl) {
        var key = ctrl.getAttribute("data-filter");
        var val = normalize(ctrl.value);
        if (val) state[key] = val;
      });

      var shown = 0;
      items.forEach(function (item) {
        var visible = true;
        for (var key in state) {
          if (key === "q") {
            var haystack = normalize(item.getAttribute("data-search") || item.textContent);
            if (haystack.indexOf(state.q) === -1) { visible = false; break; }
          } else {
            var raw = item.getAttribute("data-" + key) || "";
            var tokens = normalize(raw).split("|");
            if (tokens.indexOf(state[key]) === -1) { visible = false; break; }
          }
        }
        item.hidden = !visible;
        if (visible) shown++;
      });

      if (countEl) countEl.textContent = shown + " / " + items.length;

      var qs = new URLSearchParams();
      for (var k in state) qs.set(k, state[k]);
      var newUrl = window.location.pathname + (qs.toString() ? "?" + qs.toString() : "");
      window.history.replaceState(null, "", newUrl);
    }

    controls.forEach(function (ctrl) {
      var evt = ctrl.tagName === "SELECT" ? "change" : "input";
      ctrl.addEventListener(evt, apply);
    });

    var resetBtn = root.querySelector("[data-filter-reset]");
    if (resetBtn) {
      resetBtn.addEventListener("click", function () {
        controls.forEach(function (ctrl) { ctrl.value = ""; });
        apply();
      });
    }

    apply();
  }

  document.addEventListener("DOMContentLoaded", function () {
    Array.prototype.slice.call(document.querySelectorAll("[data-filter-group]")).forEach(initFilterGroup);
  });
})();
