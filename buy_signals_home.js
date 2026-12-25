(function () {
  "use strict";
  var root = document.getElementById("buy-signals-home");
  if (!root) return;

  function money(v) {
    if (v == null || !isFinite(v)) return "—";
    return Number(v).toLocaleString("en-US", { style: "currency", currency: "USD", maximumFractionDigits: 0 });
  }
  function pct(v) {
    if (v == null || !isFinite(v)) return "—";
    var n = v * 100;
    return (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n).toFixed(2) + "%";
  }
  function set(id, text) {
    var node = document.getElementById(id);
    if (node) node.textContent = text;
  }

  fetch("data/buy_signals/summary.json", { cache: "no-store" })
    .then(function (r) { if (!r.ok) throw new Error("summary"); return r.json(); })
    .then(function (s) {
      set("bs-home-count", String(s.signal_count ?? 0));
      set("bs-home-latest", s.latest_signal ? s.latest_signal.ticker : "None yet");
      set("bs-home-avg", pct(s.average_forward_return));
      set("bs-home-win", s.win_rate == null ? "—" : (s.win_rate * 100).toFixed(1) + "%");
      set("bs-home-best", s.best_performer ? s.best_performer.ticker + " " + pct(s.best_performer.forward_return) : "—");
      set("bs-home-qqq", pct(s.average_vs_qqq));
      set("bs-home-updated", s.last_successful_update && window.prettyEtStamp ? window.prettyEtStamp(s.last_successful_update) : (s.last_successful_update || "—"));
    })
    .catch(function () {
      set("bs-home-updated", "Update unavailable");
    });
})();
