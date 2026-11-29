/* Presentation switches. Numbers never live here. */
window.SIFT_CONFIG = {
  SHOW_VIDEOS: false,
  YT_CHANNEL_ID: "UCj690ASlL5fY-2DIuR1InPA",
  YT_HANDLE: "@SIFTstrategies",
  YT_SHORTS_URL: "https://www.youtube.com/@SIFTstrategies/shorts"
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
