/* SIFT Every Test We Ran: render test_ledger.json + luck_check.json. Presentation only. */
(function () {
  "use strict";

  var STATUS_ORDER = ["passed", "failed", "retired", "on watch"];
  var STATUS_LABEL = {
    passed: "Passed",
    failed: "Failed",
    retired: "Retired",
    "on watch": "On watch"
  };
  var STATUS_CLASS = {
    passed: "tx-pass",
    failed: "tx-fail",
    retired: "tx-retired",
    "on watch": "tx-watch"
  };

  var state = {
    rows: [],
    statusCounts: { passed: 0, failed: 0, retired: 0, "on watch": 0 },
    filter: "all",
    query: "",
    sortKey: "date",
    sortDir: "desc",
    openIds: {}
  };

  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"]/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c];
    });
  }

  function dash() { return "—"; }

  function isNull(v) {
    return v == null || (typeof v === "number" && !isFinite(v));
  }

  function fmtScore(v) {
    if (isNull(v)) return dash();
    return String(v) + "/25";
  }

  function fmtPct(v) {
    if (isNull(v)) return dash();
    var pct = v * 100;
    var abs = Math.abs(pct);
    var body = abs.toFixed(1).replace(/\.0$/, "");
    if (pct < 0) return "−" + body + "%";
    if (pct > 0) return body + "%";
    return "0%";
  }

  function fmtNum(v, digits) {
    if (isNull(v)) return dash();
    var n = Number(v);
    if (!isFinite(n)) return dash();
    if (digits == null) return String(n);
    return n.toFixed(digits);
  }

  function fmtInt(v) {
    if (isNull(v)) return dash();
    return String(v);
  }

  function formatEt(iso) {
    if (!iso) return "";
    var d = new Date(iso);
    if (isNaN(d.getTime())) return String(iso) + " ET";
    try {
      return new Intl.DateTimeFormat("en-US", {
        timeZone: "America/New_York",
        year: "numeric",
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit"
      }).format(d) + " ET";
    } catch (e) {
      return String(iso) + " ET";
    }
  }

  function statusBadge(status) {
    var key = status || "";
    var cls = STATUS_CLASS[key] || "tx-retired";
    var label = STATUS_LABEL[key] || key || "Unknown";
    return '<span class="tv-b ' + cls + '">' + esc(label) + "</span>";
  }

  function showSampleBanner(on) {
    var el = document.getElementById("tx-sample");
    if (!el) return;
    if (on) el.removeAttribute("hidden");
    else el.setAttribute("hidden", "");
  }

  function renderHeadline(ledger) {
    var h = ledger.headline || {};
    var el = document.getElementById("tx-headline");
    if (el) el.textContent = h.text || "Test ledger loaded.";
    var sub = document.getElementById("tx-subline");
    if (sub) {
      var n = h.reached_18_of_25;
      sub.textContent = isNull(n) ? "" : (n + " reached 18/25 at some point");
    }
    var asof = document.getElementById("tx-asof");
    if (asof) {
      var label = formatEt(ledger.generated_at);
      asof.textContent = label ? ("Generated " + label) : "";
    }
  }

  function renderFamilies(ledger) {
    var box = document.getElementById("tx-families");
    if (!box) return;
    var vc = ledger.variant_counts || {};
    var families = Array.isArray(vc.by_family) ? vc.by_family : [];
    if (!families.length) {
      box.innerHTML = "<p class=\"tx-fam-note\">No family counts yet.</p>";
      return;
    }
    var rows = families.map(function (f) {
      return "<tr><td>" + esc(f.family) + "</td>" +
        "<td class=\"num\">" + esc(fmtInt(f.variants)) + "</td>" +
        "<td class=\"num\">" + esc(fmtInt(f.cumulative)) + "</td></tr>";
    }).join("");
    var note = vc.desk_deflation_count_note
      ? "<p class=\"tx-fam-note\">" + esc(vc.desk_deflation_count_note) + "</p>"
      : "";
    box.innerHTML =
      "<table class=\"tx-fam-table\"><thead><tr>" +
      "<th>Family</th><th class=\"num\">Variants</th><th class=\"num\">Cumulative</th>" +
      "</tr></thead><tbody>" + rows + "</tbody></table>" + note;
  }

  function renderLuck(luck) {
    var box = document.getElementById("tx-luck");
    if (!box) return;
    if (!luck) {
      box.innerHTML = "<p>Luck check not available yet.</p>";
      return;
    }
    var data = luck.data || {};
    var pct = isNull(luck.pct_ge_18) ? dash() : (Number(luck.pct_ge_18).toFixed(1).replace(/\.0$/, "") + "%");
    box.innerHTML =
      "<ul class=\"tx-luck-lines\">" +
      "<li>Best out-of-sample Sharpe pure luck reached: <b>" + esc(fmtNum(luck.best_sharpe, 2)) + "</b></li>" +
      "<li>Best score pure luck reached: <b>" + esc(fmtScore(luck.best_score)) + "</b></li>" +
      "<li>Share of random strategies scoring 18/25 or higher: <b>" + esc(pct) + "</b></li>" +
      "</ul>" +
      "<p class=\"tx-luck-meta\">" +
      esc(luck.date || "") +
      " · " + esc(fmtInt(luck.n_random)) + " random strategies" +
      " · seed " + esc(fmtInt(luck.seed)) +
      (data.through ? " · data through " + esc(data.through) : "") +
      (luck.method ? "<br>" + esc(luck.method) : "") +
      "</p>";
  }

  function countStatuses(rows) {
    var c = { passed: 0, failed: 0, retired: 0, "on watch": 0 };
    rows.forEach(function (r) {
      if (c[r.status] != null) c[r.status] += 1;
    });
    return c;
  }

  function renderFilters() {
    var box = document.getElementById("tx-filters");
    if (!box) return;
    var counts = state.statusCounts;
    var total = state.rows.length;
    var chips = [
      { key: "all", label: "All", n: total }
    ].concat(STATUS_ORDER.map(function (k) {
      return { key: k, label: STATUS_LABEL[k], n: counts[k] || 0 };
    }));
    box.innerHTML = chips.map(function (chip) {
      var pressed = state.filter === chip.key ? "true" : "false";
      return "<button type=\"button\" data-filter=\"" + esc(chip.key) + "\" aria-pressed=\"" + pressed + "\">" +
        esc(chip.label) + " <span class=\"n\">" + chip.n + "</span></button>";
    }).join("");
  }

  function rowMatches(row) {
    if (state.filter !== "all" && row.status !== state.filter) return false;
    var q = state.query.trim().toLowerCase();
    if (!q) return true;
    var hay = [row.name, row.family, row.description].join(" ").toLowerCase();
    return hay.indexOf(q) >= 0;
  }

  function sortValue(row, key) {
    if (key === "name") return row.name || "";
    if (key === "family") return (row.family || "") + "\0" + (row.name || "");
    if (key === "status") return row.status || "";
    if (key === "date") return row.date || "";
    if (key === "score_25") return row.score_25;
    if (key === "max_drawdown") return row.max_drawdown;
    if (key === "oos_sharpe") return row.oos_sharpe;
    return row[key];
  }

  function compareRows(a, b) {
    var av = sortValue(a, state.sortKey);
    var bv = sortValue(b, state.sortKey);
    var aNull = isNull(av) || av === "";
    var bNull = isNull(bv) || bv === "";
    if (aNull && bNull) return 0;
    if (aNull) return 1;
    if (bNull) return -1;
    var cmp;
    if (typeof av === "number" && typeof bv === "number") cmp = av - bv;
    else cmp = String(av).localeCompare(String(bv), undefined, { numeric: true, sensitivity: "base" });
    return state.sortDir === "asc" ? cmp : -cmp;
  }

  function filteredSorted() {
    return state.rows.filter(rowMatches).sort(compareRows);
  }

  function detailsHtml(row) {
    var first = row.first_result || {};
    var prereg = esc(row.prereg_label || dash());
    if (row.prereg_hash) {
      prereg += "<div class=\"mono\">" + esc(row.prereg_hash) + "</div>";
    }
    var grave = row.graveyard_link
      ? "<a class=\"more\" href=\"" + esc(row.graveyard_link) + "\">See ruled-out strategies</a>"
      : "";
    return "<div class=\"tx-det\">" +
      "<h4>Description</h4><p>" + esc(row.description || dash()) + "</p>" +
      "<dl class=\"kv\">" +
      "<dt>First tested</dt><dd>" + esc(row.date || dash()) + "</dd>" +
      "<dt>Last evaluated</dt><dd>" + esc(row.last_evaluated || dash()) + "</dd>" +
      "<dt>Preregistration</dt><dd>" + prereg + "</dd>" +
      "<dt>Deflated Sharpe</dt><dd>" + esc(fmtNum(row.deflated_sharpe, 2)) + "</dd>" +
      "<dt>Trades</dt><dd>" + esc(fmtInt(row.trades)) + "</dd>" +
      "<dt>Eligibility</dt><dd>" + esc(row.eligibility || dash()) + "</dd>" +
      "<dt>Status reason</dt><dd>" + esc(row.status_reason || dash()) + "</dd>" +
      "<dt>First result</dt><dd>" +
        esc(first.date || dash()) +
        " · score " + esc(fmtScore(first.score_25)) +
        " · DD " + esc(fmtPct(first.max_drawdown)) +
        " · OOS " + esc(fmtNum(first.oos_sharpe, 2)) +
      "</dd>" +
      "</dl>" + grave +
      "</div>";
  }

  function renderMobile(rows) {
    if (!rows.length) return "<p class=\"tx-empty\">No tests match this filter.</p>";
    return "<div class=\"tx-cards\">" + rows.map(function (row) {
      var open = state.openIds[row.id] ? " open" : "";
      return "<details class=\"tx-row\" data-id=\"" + esc(row.id) + "\"" + open + ">" +
        "<summary>" +
        "<span class=\"nm\">" + esc(row.name) + "<span class=\"fam\">" + esc(row.family || "") + "</span></span>" +
        "<span class=\"sc\">" + esc(fmtScore(row.score_25)) + "</span>" +
        "<span class=\"st\">" + statusBadge(row.status) + "</span>" +
        "</summary>" + detailsHtml(row) +
        "</details>";
    }).join("") + "</div>";
  }

  function ariaSort(key) {
    if (state.sortKey !== key) return "none";
    return state.sortDir === "asc" ? "ascending" : "descending";
  }

  function th(key, label, num) {
    return "<th class=\"" + (num ? "num" : "") + "\" aria-sort=\"" + ariaSort(key) + "\">" +
      "<button type=\"button\" data-sort=\"" + esc(key) + "\">" + esc(label) + "</button></th>";
  }

  function renderDesktop(rows) {
    var head =
      "<thead><tr>" +
      th("date", "Date") +
      th("name", "Family / idea") +
      th("score_25", "Score", true) +
      th("max_drawdown", "Max drawdown", true) +
      th("oos_sharpe", "OOS Sharpe", true) +
      th("status", "Status") +
      "<th><span class=\"sr-only\">Expand</span></th>" +
      "</tr></thead>";
    if (!rows.length) {
      return "<div class=\"tx-desk\"><table>" + head +
        "<tbody><tr><td colspan=\"7\"><p class=\"tx-empty\">No tests match this filter.</p></td></tr></tbody></table></div>";
    }
    var body = rows.map(function (row) {
      var open = !!state.openIds[row.id];
      var main =
        "<tr class=\"" + (open ? "is-open" : "") + "\" data-id=\"" + esc(row.id) + "\" tabindex=\"0\">" +
        "<td>" + esc(row.date || dash()) + "</td>" +
        "<td><span class=\"idea-name\">" + esc(row.name) + "</span>" +
          "<span class=\"idea-fam\">" + esc(row.family || "") + "</span></td>" +
        "<td class=\"num\">" + esc(fmtScore(row.score_25)) + "</td>" +
        "<td class=\"num\">" + esc(fmtPct(row.max_drawdown)) + "</td>" +
        "<td class=\"num\">" + esc(fmtNum(row.oos_sharpe, 2)) + "</td>" +
        "<td>" + statusBadge(row.status) + "</td>" +
        "<td><button type=\"button\" class=\"tx-expand\" data-expand=\"" + esc(row.id) + "\" aria-expanded=\"" +
          (open ? "true" : "false") + "\">" + (open ? "Hide" : "Show") + "</button></td>" +
        "</tr>";
      var detail = open
        ? "<tr class=\"tx-detail-row\" data-detail=\"" + esc(row.id) + "\"><td colspan=\"7\">" + detailsHtml(row) + "</td></tr>"
        : "";
      return main + detail;
    }).join("");
    return "<div class=\"tx-desk\"><table>" + head + "<tbody>" + body + "</tbody></table></div>";
  }

  function renderTable() {
    var wrap = document.getElementById("tx-table-wrap");
    if (!wrap) return;
    var rows = filteredSorted();
    var meta = document.getElementById("tx-table-meta");
    if (meta) meta.textContent = rows.length + " shown";
    wrap.innerHTML = renderMobile(rows) + renderDesktop(rows);
  }

  function toggleOpen(id) {
    if (state.openIds[id]) delete state.openIds[id];
    else state.openIds[id] = true;
    renderTable();
  }

  function bind() {
    var filters = document.getElementById("tx-filters");
    if (filters) {
      filters.addEventListener("click", function (e) {
        var btn = e.target.closest("button[data-filter]");
        if (!btn) return;
        state.filter = btn.getAttribute("data-filter") || "all";
        renderFilters();
        renderTable();
      });
    }
    var q = document.getElementById("tx-q");
    if (q) {
      q.addEventListener("input", function () {
        state.query = q.value || "";
        renderTable();
      });
    }
    var wrap = document.getElementById("tx-table-wrap");
    if (!wrap) return;
    wrap.addEventListener("toggle", function (e) {
      var det = e.target;
      if (!det || !det.classList || !det.classList.contains("tx-row")) return;
      var id = det.getAttribute("data-id");
      if (!id) return;
      if (det.open) state.openIds[id] = true;
      else delete state.openIds[id];
    }, true);
    wrap.addEventListener("click", function (e) {
      var sortBtn = e.target.closest("button[data-sort]");
      if (sortBtn) {
        var key = sortBtn.getAttribute("data-sort");
        if (state.sortKey === key) state.sortDir = state.sortDir === "asc" ? "desc" : "asc";
        else {
          state.sortKey = key;
          state.sortDir = key === "name" || key === "family" || key === "status" ? "asc" : "desc";
        }
        renderTable();
        return;
      }
      var expand = e.target.closest("button[data-expand]");
      if (expand) {
        e.stopPropagation();
        toggleOpen(expand.getAttribute("data-expand"));
        return;
      }
      var tr = e.target.closest("tbody tr[data-id]");
      if (tr && !e.target.closest("a")) {
        toggleOpen(tr.getAttribute("data-id"));
      }
    });
    wrap.addEventListener("keydown", function (e) {
      if (e.key !== "Enter" && e.key !== " ") return;
      var tr = e.target.closest("tbody tr[data-id]");
      if (!tr) return;
      e.preventDefault();
      toggleOpen(tr.getAttribute("data-id"));
    });
  }

  function applyLedger(ledger) {
    state.rows = Array.isArray(ledger.rows) ? ledger.rows.slice() : [];
    state.statusCounts = ledger.status_counts || countStatuses(state.rows);
    renderHeadline(ledger);
    renderFamilies(ledger);
    renderFilters();
    renderTable();
  }

  function load() {
    bind();
    var ledgerP = fetch("data/test_ledger.json", { cache: "no-store" })
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      });
    var luckP = fetch("data/luck_check.json", { cache: "no-store" })
      .then(function (r) {
        if (!r.ok) throw new Error("HTTP " + r.status);
        return r.json();
      })
      .catch(function () { return null; });

    Promise.all([ledgerP, luckP]).then(function (pair) {
      var ledger = pair[0];
      var luck = pair[1];
      showSampleBanner(!!(ledger && ledger.sample) || !!(luck && luck.sample));
      applyLedger(ledger || { rows: [] });
      renderLuck(luck);
      window.__txReady = true;
    }).catch(function (e) {
      showSampleBanner(false);
      var wrap = document.getElementById("tx-table-wrap");
      if (wrap) wrap.innerHTML = "<p class=\"tx-empty\">The test ledger could not load.</p>";
      var hl = document.getElementById("tx-headline");
      if (hl) hl.textContent = "Test ledger unavailable.";
      renderLuck(null);
      window.__txError = String(e);
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", load);
  else load();
})();
