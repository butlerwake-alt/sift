/* Show only public Shorts explicitly approved for the SIFT site. */
(function () {
  "use strict";

  function element(tag, text) {
    var node = document.createElement(tag);
    if (text) node.textContent = text;
    return node;
  }

  function publicShorts(config) {
    var items = Array.isArray(config.SHORTS) ? config.SHORTS : [];
    return items.filter(function (item) {
      return item && /^[\w-]{11}$/.test(item.youtubeId || "") &&
        typeof item.title === "string" && item.title.trim() &&
        typeof item.date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(item.date);
    }).sort(function (a, b) { return b.date.localeCompare(a.date); });
  }

  function shortCard(short) {
    var card = element("article");
    card.className = "video-card";
    card.append(element("h2", short.title));
    var heading = element("p");
    var date = element("time", short.date);
    date.dateTime = short.date;
    heading.append(date);
    card.append(heading);
    if (short.summary) card.append(element("p", short.summary));

    var play = element("button", "Play short");
    play.type = "button";
    play.className = "btn-cta";
    play.setAttribute("aria-label", "Play " + short.title);
    play.addEventListener("click", function () {
      var frame = element("iframe");
      frame.src = "https://www.youtube-nocookie.com/embed/" + short.youtubeId + "?autoplay=1";
      frame.title = short.title;
      frame.setAttribute("allowfullscreen", "");
      frame.setAttribute("allow", "autoplay; encrypted-media; picture-in-picture");
      frame.setAttribute("referrerpolicy", "strict-origin-when-cross-origin");
      play.replaceWith(frame);
      frame.focus();
    }, { once: true });

    var links = element("p");
    var youtube = element("a", "Watch on YouTube");
    youtube.href = "https://www.youtube.com/shorts/" + short.youtubeId;
    links.append(youtube);
    if (typeof short.researchPath === "string" && /^(?:bots|strategy|research)\.html(?:[?#][^\s]*)?$/.test(short.researchPath)) {
      var research = element("a", "Read the research");
      research.href = short.researchPath;
      links.append(document.createTextNode(" · "), research);
    }
    card.append(play, links);
    return card;
  }

  window.renderVideos = function renderVideos() {
    var config = window.SIFT_CONFIG || {};
    if (config.SHOW_VIDEOS !== true) return;
    var shorts = publicShorts(config);
    var teaser = document.getElementById("shorts-teaser");
    if (teaser && shorts.length) teaser.hidden = false;
    var root = document.getElementById("videos-root");
    if (!root || root.dataset.ready === "1") return;
    root.dataset.ready = "1";
    if (!shorts.length) {
      root.append(element("p", "Published Shorts will appear here."));
      return;
    }
    var grid = element("div");
    grid.className = "video-grid";
    shorts.forEach(function (short) { grid.append(shortCard(short)); });
    root.append(grid);
  };
})();
