/* Presentation switches. Numbers never live here. */
window.SIFT_CONFIG = {
  SHOW_VIDEOS: false,
  /* Public Shorts only. Each entry: youtubeId, title, date, summary, researchPath. */
  SHORTS: [],
  YT_CHANNEL_ID: "UCj690ASlL5fY-2DIuR1InPA",
  YT_HANDLE: "@SIFTstrategies",
  YT_SHORTS_URL: "https://www.youtube.com/@SIFTstrategies/shorts",
  /* "Forward results" highlight on the homepage lab. Methodology sets 12 months of forward marks,
     no forward drawdown breach and a benchmark beat, but no closed-trade minimum. This display
     setting fills that gap; it mirrors the 15-trade floor used for the Historical Backtest label. */
  FORWARD_RESULTS_MIN_CLOSED_TRADES: 15
};

/** Pretty-print timestamps for visible stamps: "Mon D, YYYY, h:mm AM/PM ET". */
window.__prettyEtStamp = function prettyEtStampCore(value) {
  if (!value) return "—";
  var text = String(value).trim();
  if (/[A-Za-z]{3}\s+\d{1,2},\s+\d{4}/.test(text) || /\bET\b/.test(text)) return text;
  var ms = Date.parse(text);
  if (!isFinite(ms)) {
    var m = text.match(/^(\d{4})-(\d{2})-(\d{2})$/);
    if (m) {
      var names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
      return names[Number(m[2]) - 1] + " " + Number(m[3]) + ", " + m[1];
    }
    return text;
  }
  try {
    return new Intl.DateTimeFormat("en-US", {
      timeZone: "America/New_York",
      month: "short",
      day: "numeric",
      year: "numeric",
      hour: "numeric",
      minute: "2-digit",
      hour12: true
    }).format(ms) + " ET";
  } catch (err) {
    return text;
  }
};
window.prettyEtStamp = window.__prettyEtStamp;

/* Freshness badges. A data file's own timestamp decides the label; nothing here is a statistic. */
window.SiftFresh = (function () {
  var STALE_AFTER_DAYS = 2;
  var DAY_MS = 86400000;
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var keyFmt = null;
  try {
    keyFmt = new Intl.DateTimeFormat("en-CA", { timeZone: "America/New_York", year: "numeric", month: "2-digit", day: "2-digit" });
  } catch (err) {}

  function etKey(ms) {
    if (!keyFmt) return new Date(ms).toISOString().slice(0, 10);
    return keyFmt.format(ms);
  }
  function keyDays(key) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(key);
    return m ? Date.UTC(+m[1], +m[2] - 1, +m[3]) / DAY_MS : NaN;
  }
  function shortKey(key) {
    var m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(key);
    return m ? MONTHS[+m[2] - 1] + " " + (+m[3]) : key;
  }
  function esc(s) {
    return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }

  /* value: ISO timestamp or YYYY-MM-DD. now: ms, defaults to the clock (window.__SIFT_NOW overrides for tests). */
  function status(value, now) {
    if (value == null || value === "") return { state: "unknown", label: "Update time not reported", key: "" };
    var text = String(value).trim();
    var dateOnly = /^\d{4}-\d{2}-\d{2}$/.test(text);
    var ms = dateOnly ? NaN : Date.parse(text);
    if (!dateOnly && !isFinite(ms)) return { state: "unknown", label: "Update time not reported", key: "" };
    var nowMs = now != null ? now : (window.__SIFT_NOW || Date.now());
    var key = dateOnly ? text : etKey(ms);
    var diff = keyDays(etKey(nowMs)) - keyDays(key);
    if (!isFinite(diff)) return { state: "unknown", label: "Update time not reported", key: key };
    if (diff < 0) diff = 0;
    var stale = dateOnly ? diff > STALE_AFTER_DAYS : (nowMs - ms) > STALE_AFTER_DAYS * DAY_MS;
    var out = { state: "recent", label: "", key: key, days: diff };
    if (stale) {
      out.state = "stale";
      out.label = "Stale · last updated " + shortKey(key);
    } else if (diff === 0) {
      out.state = "today";
      out.label = "Updated today";
    } else if (diff === 1) {
      out.label = "Updated yesterday";
    } else {
      out.label = "Updated " + diff + " days ago";
    }
    return out;
  }

  function badge(value, opts) {
    var s = status(value, opts && opts.now);
    var pretty = typeof window.prettyEtStamp === "function" && s.state !== "unknown" ? window.prettyEtStamp(value) : "";
    var prefix = opts && opts.prefix ? esc(opts.prefix) + " " : "";
    var title = s.state === "unknown" ? "This data file has no timestamp" : "Data file timestamp: " + pretty;
    return '<span class="fresh fresh-' + s.state + '" title="' + esc(title) + '" data-fresh-state="' + s.state + '"><i class="fresh-dot" aria-hidden="true"></i>' + prefix + esc(s.label) + "</span>";
  }

  function mount(node, value, opts) {
    if (typeof node === "string") node = document.getElementById(node);
    if (!node) return null;
    node.innerHTML = badge(value, opts);
    return node;
  }

  return { status: status, badge: badge, mount: mount, STALE_AFTER_DAYS: STALE_AFTER_DAYS };
})();
