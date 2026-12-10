/* SIFT Rejected Strategies: renders compact rejected-strategy cards from data/rejected.json. */
(function () {
  "use strict";
  var RED = /drawdown|negative after costs/i;

  function el(tag, cls, text) {
    var n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text != null) n.textContent = text;
    return n;
  }

  function render(data) {
    var ideas = Array.isArray(data.ideas) ? data.ideas : [];
    var count = document.getElementById("rj-count");
    if (count && ideas.length) {
      count.innerHTML = "";
      count.appendChild(el("b", null, String(ideas.length)));
      count.appendChild(document.createTextNode(" " + (data.count_label || "rejected")));
    }
    var list = document.getElementById("rj-list");
    if (!list) return;
    list.innerHTML = "";
    ideas.forEach(function (idea) {
      var li = el("li", "rj-card");
      var head = el("div", "rj-head");
      var x = el("span", "rj-x", "✕");
      x.setAttribute("aria-hidden", "true");
      head.appendChild(x);
      head.appendChild(el("h2", "rj-name", idea.name));
      li.appendChild(head);
      var tags = (idea.tags || []).slice(0, 2);
      if (tags.length) {
        var tw = el("div", "rj-tags");
        tags.forEach(function (t) {
          tw.appendChild(el("span", "rj-tag" + (RED.test(t) ? " rj-red" : ""), t));
        });
        li.appendChild(tw);
      }
      li.appendChild(el("p", "rj-why", idea.why));
      list.appendChild(li);
    });
    window.__rjReady = true;
  }

  fetch("data/rejected.json", { cache: "no-store" })
    .then(function (r) { if (!r.ok) throw new Error("HTTP " + r.status); return r.json(); })
    .then(render)
    .catch(function (e) {
      var list = document.getElementById("rj-list");
      if (list) list.appendChild(el("li", "fine", "The Rejected Strategies list could not load."));
      window.__rjError = String(e);
    });
})();
