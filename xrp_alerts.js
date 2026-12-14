(async function renderXrpAlerts() {
  const status = document.getElementById("xrp-alert-status");
  const list = document.getElementById("xrp-alert-list");

  try {
    const response = await fetch("./data/xrp_alerts.json", { cache: "no-cache" });
    if (!response.ok) throw new Error("Alert feed unavailable");
    const feed = await response.json();
    const observations = [];
    if (feed.sources.ledger) {
      observations.push("Wallet snapshot observed " + new Date(feed.sources.ledger).toLocaleString());
    }
    if (feed.sources.fund) observations.push("Bitwise holdings as of " + feed.sources.fund);
    const summary = !observations.length ? "No wallet or ETF snapshot has been recorded yet, so there are no accumulation alerts to show."
      : feed.alerts.length ? observations.join(" · ")
        : "No qualifying alerts yet. " + observations.join(" · ");
    status.textContent = summary;

    for (const event of feed.alerts.slice(0, 8)) {
      const item = document.createElement("li");
      item.className = "xrp-item";
      const title = document.createElement("h3");
      title.textContent = event.title;
      const date = document.createElement("time");
      date.dateTime = event.observed_at;
      date.textContent = "Detected " + new Date(event.observed_at).toLocaleString();
      const detail = document.createElement("p");
      detail.textContent = event.detail;
      const sources = document.createElement("ul");
      for (const [label, url] of event.links) {
        const source = document.createElement("li");
        const link = document.createElement("a");
        link.href = url;
        link.textContent = label;
        source.append(link);
        sources.append(source);
      }
      item.append(title, date, detail, sources);
      list.append(item);
    }
  } catch {
    status.textContent = "XRP alerts are temporarily unavailable.";
  }
})();
